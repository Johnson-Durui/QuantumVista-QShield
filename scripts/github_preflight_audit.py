"""
GitHub Open-Source Pre-Flight Audit
===================================
Run before pushing QuantumVista Studio v9.0.0 + QShield PQC Enterprise v2.0.0 to GitHub.

Checks (exit code 0 only when every check passes):
  1. SECRETS     -- zero hardcoded secrets / tokens (GitHub, AWS, Google, Slack, OpenAI-style keys,
                    PEM private-key bodies, generic `password/secret/token = "..."` literals).
  2. CACHES      -- zero tracked `.venv/`, `node_modules/`, `__pycache__/`, `.pytest_cache/`, `*.pyc`,
                    `*.db(-wal|-shm)`, `*.obj/*.exp/*.lib/*.pdb`, `.env` files in any git repo
                    (root + both sub-repos); every on-disk cache dir must be git-ignored.
                    Without git (e.g. a release mirror) cache dirs must not exist at all.
  3. OSS FILES   -- LICENSE, README.md, README_EN.md, SECURITY.md, CONTRIBUTING.md, CITATION.cff,
                    CHANGELOG.md, .gitignore, .github/workflows/ci.yml, issue & PR templates present
                    and well-formed (CFF 1.2.0 required keys, ci.yml jobs, .gitignore patterns).
  4. PYTHON AST  -- 0 security warnings (bare except, eval/exec, os.system, mutable defaults,
                    subprocess shell=True) across both repos, scripts/ and launch_flagship.py.
  5. LINKS       -- 0 broken relative Markdown links/images across every *.md file in the tree.
  6. FILE SIZES  -- no file > 50 MB (GitHub hard limit 100 MB) outside ignored directories.

Usage:
    python scripts/github_preflight_audit.py [--root PATH] [--json OUT.json]
Standard library only.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import unquote

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_ROOT = Path(__file__).resolve().parents[1]
SUB_REPOS = ("01-quantum-cloud-platform", "02-pqc-security-platform")

# Directories never scanned for content (dependencies, build output, VCS, caches, runtime data).
WALK_SKIP_DIRS = {
    ".git", ".venv", "venv", "env", "node_modules", "web_dist", "dist", "build", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".vite", "data", "_tmp_w4wx",
}
CACHE_DIR_NAMES = {".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
FORBIDDEN_TRACKED_SEGMENTS = {".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
FORBIDDEN_TRACKED_SUFFIXES = (".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".obj", ".exp", ".lib", ".pdb", ".ilk")
FORBIDDEN_TRACKED_NAMES = {".env", ".DS_Store", "Thumbs.db"}

TEXT_EXTS = {
    ".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx", ".json", ".yml", ".yaml", ".toml", ".cfg", ".ini",
    ".md", ".txt", ".cpp", ".h", ".hpp", ".c", ".cmake", ".ps1", ".bat", ".sh", ".html", ".css", ".env",
    ".cff", ".conf", ".dockerfile",
}
TEXT_NAMES = {"Dockerfile", "Makefile", "LICENSE", ".gitignore", ".env", "CMakeLists.txt"}

SECRET_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("github_token", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b")),
    ("github_fine_grained_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{60,}\b")),
    ("aws_access_key_id", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("slack_token", re.compile(r"\bxox[abprs]-[0-9A-Za-z\-]{10,}\b")),
    ("openai_style_key", re.compile(r"\bsk-(proj-)?[A-Za-z0-9_\-]{32,}\b")),
    ("stripe_live_key", re.compile(r"\b(sk|rk)_live_[0-9A-Za-z]{20,}\b")),
    ("pem_private_key_body", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----\s*[\r\n]+[A-Za-z0-9+/=]{40,}")),
    (
        "generic_secret_assignment",
        re.compile(
            r"(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret)\b"
            r"\s*[:=]\s*[\"']([^\"'\s]{16,})[\"']"
        ),
    ),
]
# Values that are obviously placeholders / demo fixtures rather than credentials.
PLACEHOLDER_RE = re.compile(
    r"(?i)(example|placeholder|changeme|change-me|your[-_]|dummy|sample|test|demo|fake|xxxx|\$\{|<[^>]+>|redacted|not-a-secret)"
)
ALLOW_MARKER = "preflight: allow"

REQUIRED_FILES = (
    "LICENSE",
    "README.md",
    "README_EN.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CITATION.cff",
    "CHANGELOG.md",
    ".gitignore",
    ".github/workflows/ci.yml",
    ".github/ISSUE_TEMPLATE/bug_report.md",
    ".github/ISSUE_TEMPLATE/feature_request.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
)
REQUIRED_GITIGNORE_PATTERNS = (".venv/", "node_modules/", "__pycache__/", ".pytest_cache/", "*.db", ".env")

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+(?:\s+\"[^\"]*\")?)\)")
FENCE_RE = re.compile(r"^(```|~~~).*?^\1", re.DOTALL | re.MULTILINE)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")


class Report:
    def __init__(self) -> None:
        self.sections: Dict[str, Dict[str, object]] = {}

    def add(self, name: str, errors: List[str], info: str, warnings: Optional[List[str]] = None) -> None:
        self.sections[name] = {"passed": not errors, "errors": errors, "warnings": warnings or [], "info": info}

    @property
    def passed(self) -> bool:
        return all(s["passed"] for s in self.sections.values())


def walk_files(root: Path) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in WALK_SKIP_DIRS]
        for fn in filenames:
            yield Path(dirpath) / fn


def is_text_candidate(p: Path) -> bool:
    return p.suffix.lower() in TEXT_EXTS or p.name in TEXT_NAMES


def rel(p: Path, root: Path) -> str:
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return p.as_posix()


# --------------------------------------------------------------------------- 1. secrets
def check_secrets(root: Path) -> Tuple[List[str], str]:
    errors: List[str] = []
    scanned = 0
    for p in walk_files(root):
        if not is_text_candidate(p):
            continue
        try:
            if p.stat().st_size > 5_000_000:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        scanned += 1
        lines = text.splitlines()
        for kind, pat in SECRET_PATTERNS:
            for m in pat.finditer(text):
                line_no = text.count("\n", 0, m.start()) + 1
                line = lines[line_no - 1] if 0 < line_no <= len(lines) else ""
                if ALLOW_MARKER in line:
                    continue
                if kind == "generic_secret_assignment":
                    value = m.group(2)
                    if PLACEHOLDER_RE.search(value) or PLACEHOLDER_RE.search(line):
                        continue
                    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", value) and "_" in value and value.upper() == value:
                        continue  # ENV_VAR_NAME references, not values
                snippet = m.group(0)
                masked = snippet[:6] + "..." + snippet[-2:] if len(snippet) > 12 else "***"
                errors.append(f"{rel(p, root)}:{line_no} possible {kind} ({masked})")
    return errors, f"scanned {scanned} text files"


# --------------------------------------------------------------------------- 2. caches
def _git_repos(root: Path) -> List[Path]:
    repos = []
    for cand in [root] + [root / s for s in SUB_REPOS]:
        if (cand / ".git").exists():
            repos.append(cand)
    return repos


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")


def _is_forbidden_tracked(path: str) -> bool:
    parts = path.split("/")
    if any(seg in FORBIDDEN_TRACKED_SEGMENTS for seg in parts[:-1]):
        return True
    name = parts[-1]
    return name in FORBIDDEN_TRACKED_NAMES or name.endswith(FORBIDDEN_TRACKED_SUFFIXES)


def _find_cache_dirs(root: Path) -> List[Path]:
    found: List[Path] = []
    for dirpath, dirnames, _ in os.walk(root):
        keep = []
        for d in dirnames:
            if d == ".git":
                continue
            if d in CACHE_DIR_NAMES:
                found.append(Path(dirpath) / d)
            else:
                keep.append(d)
        dirnames[:] = keep
    return found


def check_caches(root: Path) -> Tuple[List[str], str, List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    git_ok = shutil.which("git") is not None
    repos = _git_repos(root) if git_ok else []
    cache_dirs = _find_cache_dirs(root)
    tracked_total = 0

    if repos:
        for repo in repos:
            res = _git(repo, "ls-files", "-z")
            if res.returncode != 0:
                warnings.append(f"git ls-files failed in {rel(repo, root) or '.'}: {res.stderr.strip()[:200]}")
                continue
            files = [f for f in res.stdout.split("\0") if f]
            tracked_total += len(files)
            for f in files:
                if _is_forbidden_tracked(f):
                    errors.append(f"tracked cache/artifact in repo '{rel(repo, root) or '.'}': {f}")
        for d in cache_dirs:
            owner = max((r for r in repos if d.is_relative_to(r)), key=lambda r: len(r.parts), default=None)
            if owner is None:
                errors.append(f"cache dir outside any git repo: {rel(d, root)}")
                continue
            res = _git(owner, "check-ignore", "-q", str(d.relative_to(owner).as_posix()) + "/")
            if res.returncode != 0:
                errors.append(f"cache dir NOT git-ignored in '{rel(owner, root) or '.'}': {rel(d, root)}")
        info = f"{len(repos)} git repo(s), {tracked_total} tracked files, {len(cache_dirs)} on-disk cache dirs all ignored"
    else:
        for d in cache_dirs:
            errors.append(f"cache dir present in non-git release tree: {rel(d, root)}")
        for p in walk_files(root):
            if _is_forbidden_tracked(rel(p, root)):
                errors.append(f"artifact present in non-git release tree: {rel(p, root)}")
        info = f"no git metadata (release mirror mode): {len(cache_dirs)} cache dirs found"

    for gi in [root / ".gitignore"] + [root / s / ".gitignore" for s in SUB_REPOS]:
        if not gi.is_file():
            if gi.parent == root or gi.parent.is_dir():
                errors.append(f"missing {rel(gi, root)}")
            continue
        txt = gi.read_text(encoding="utf-8", errors="replace").splitlines()
        stripped = {ln.strip() for ln in txt}
        for pat in REQUIRED_GITIGNORE_PATTERNS:
            if pat not in stripped and pat.rstrip("/") not in stripped:
                errors.append(f"{rel(gi, root)} missing ignore pattern '{pat}'")
    return errors, info, warnings


# --------------------------------------------------------------------------- 3. OSS files
def _simple_yaml_top_keys(text: str) -> Dict[str, str]:
    keys: Dict[str, str] = {}
    for ln in text.splitlines():
        m = re.match(r"^([A-Za-z][A-Za-z0-9_-]*):\s*(.*)$", ln)
        if m:
            keys[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return keys


def check_oss_files(root: Path) -> Tuple[List[str], str]:
    errors: List[str] = []
    for f in REQUIRED_FILES:
        p = root / f
        if not p.is_file():
            errors.append(f"missing required file: {f}")
        elif p.stat().st_size < 64:
            errors.append(f"required file is (nearly) empty: {f}")

    lic = root / "LICENSE"
    if lic.is_file() and "MIT License" not in lic.read_text(encoding="utf-8", errors="replace"):
        errors.append("LICENSE is not the MIT License text")

    cff = root / "CITATION.cff"
    if cff.is_file():
        raw = cff.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            errors.append("CITATION.cff has a UTF-8 BOM (GitHub's CFF parser rejects it)")
        keys = _simple_yaml_top_keys(raw.decode("utf-8", errors="replace"))
        if keys.get("cff-version") != "1.2.0":
            errors.append("CITATION.cff: cff-version must be 1.2.0")
        for k in ("message", "title", "authors", "version", "license", "type"):
            if k not in keys:
                errors.append(f"CITATION.cff: missing required key '{k}'")

    ci = root / ".github" / "workflows" / "ci.yml"
    if ci.is_file():
        txt = ci.read_text(encoding="utf-8", errors="replace")
        for token in ("on:", "jobs:", "windows-latest", "audit_portfolio_strict.py", "github_preflight_audit.py",
                      "pytest", "tsc --noEmit", "npm run build", "python-version: \"3.11\"", "node-version: \"20\""):
            if token not in txt:
                errors.append(f".github/workflows/ci.yml missing expected token: {token}")
        if "\t" in txt:
            errors.append(".github/workflows/ci.yml contains TAB characters (invalid YAML indentation)")

    for readme, other in (("README.md", "README_EN.md"), ("README_EN.md", "README.md")):
        p = root / readme
        if p.is_file() and f"({other})" not in p.read_text(encoding="utf-8", errors="replace"):
            errors.append(f"{readme} missing language-switcher link to {other}")

    sec = root / "SECURITY.md"
    if sec.is_file():
        stxt = sec.read_text(encoding="utf-8", errors="replace")
        for token in ("Report", "Ethics", "Shor"):
            if token not in stxt:
                errors.append(f"SECURITY.md missing expected section token '{token}'")
    return errors, f"{len(REQUIRED_FILES)} required governance files checked"


# --------------------------------------------------------------------------- 4. AST
def _ast_findings(tree: ast.AST) -> List[Tuple[int, str]]:
    out: List[Tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            out.append((node.lineno, "bare_except"))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in list(node.args.defaults) + [x for x in node.args.kw_defaults if x is not None]:
                if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                    out.append((node.lineno, f"mutable_default_arg:{node.name}"))
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec"):
                out.append((node.lineno, f"dangerous_call_{node.func.id}"))
            elif isinstance(node.func, ast.Attribute) and node.func.attr == "system" and isinstance(node.func.value, ast.Name) and node.func.value.id == "os":
                out.append((node.lineno, "os_system_call"))
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    out.append((node.lineno, "subprocess_shell_true"))
    return out


def check_python_ast(root: Path) -> Tuple[List[str], str]:
    errors: List[str] = []
    count = 0
    for p in walk_files(root):
        if p.suffix != ".py":
            continue
        count += 1
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"), filename=str(p))
        except SyntaxError as exc:
            errors.append(f"{rel(p, root)}:{exc.lineno} syntax_error {exc.msg}")
            continue
        for line, kind in _ast_findings(tree):
            errors.append(f"{rel(p, root)}:{line} {kind}")
    return errors, f"{count} Python files parsed"


# --------------------------------------------------------------------------- 5. links
def check_markdown_links(root: Path) -> Tuple[List[str], str]:
    errors: List[str] = []
    files = 0
    links = 0
    for p in walk_files(root):
        if p.suffix.lower() != ".md":
            continue
        files += 1
        text = INLINE_CODE_RE.sub("", FENCE_RE.sub("", p.read_text(encoding="utf-8", errors="replace")))
        for raw in LINK_RE.findall(text):
            target = raw.strip().split()[0].strip("<>")
            if target.startswith(("http://", "https://", "#", "mailto:", "file://", "data:")):
                continue
            path_part = unquote(target.split("#")[0].split("?")[0])
            if not path_part:
                continue
            links += 1
            if not (p.parent / path_part).resolve().exists():
                errors.append(f"{rel(p, root)}: broken link '{target}'")
    return errors, f"{links} relative links across {files} Markdown files"


# --------------------------------------------------------------------------- 6. sizes
def check_file_sizes(root: Path) -> Tuple[List[str], str, List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    biggest = (0, "")
    for p in walk_files(root):
        try:
            sz = p.stat().st_size
        except OSError:
            continue
        if sz > biggest[0]:
            biggest = (sz, rel(p, root))
        if sz > 100 * 1024 * 1024:
            errors.append(f"{rel(p, root)} is {sz / 1048576:.1f} MB (> GitHub 100 MB hard limit)")
        elif sz > 50 * 1024 * 1024:
            errors.append(f"{rel(p, root)} is {sz / 1048576:.1f} MB (> 50 MB, use Git LFS or exclude)")
        elif sz > 10 * 1024 * 1024:
            warnings.append(f"{rel(p, root)} is {sz / 1048576:.1f} MB")
    return errors, f"largest file {biggest[1]} ({biggest[0] / 1048576:.2f} MB)", warnings


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="GitHub open-source pre-flight audit")
    ap.add_argument("--root", default=str(DEFAULT_ROOT), help="repository root to audit")
    ap.add_argument("--json", default=None, help="optional path to write a JSON report")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()

    print("=" * 92)
    print("  GitHub Open-Source Pre-Flight Audit -- QuantumVista Studio v9.0.0 + QShield PQC Enterprise v2.0.0")
    print(f"  Root: {root}")
    print("=" * 92)

    rep = Report()
    e, i = check_secrets(root)
    rep.add("1. Hardcoded secrets / tokens", e, i)
    e, i, w = check_caches(root)
    rep.add("2. Tracked caches & .gitignore", e, i, w)
    e, i = check_oss_files(root)
    rep.add("3. Required OSS governance files", e, i)
    e, i = check_python_ast(root)
    rep.add("4. Python AST security warnings", e, i)
    e, i = check_markdown_links(root)
    rep.add("5. Broken Markdown links", e, i)
    e, i, w = check_file_sizes(root)
    rep.add("6. Large files (GitHub limits)", e, i, w)

    for name, sec in rep.sections.items():
        status = "PASS" if sec["passed"] else "FAIL"
        errs = sec["errors"]
        print(f"  [{status}] {name:<38} {len(errs):>3} issue(s) | {sec['info']}")
        for err in list(errs)[:40]:
            print(f"         - {err}")
        if len(errs) > 40:
            print(f"         ... {len(errs) - 40} more")
        for warn in list(sec["warnings"])[:10]:
            print(f"         ~ warning: {warn}")
    print("=" * 92)
    print(f"  OVERALL: {'PASS' if rep.passed else 'FAIL'}")
    print("=" * 92)

    if args.json:
        Path(args.json).write_text(json.dumps({"root": str(root), "passed": rep.passed, "sections": rep.sections},
                                              indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if rep.passed else 1


if __name__ == "__main__":
    sys.exit(main())
