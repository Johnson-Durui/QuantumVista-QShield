"""
Portfolio-Wide Integrity, Markdown Link, CMake/Build Parity, Version & UI Hygiene Audit
=======================================================================================
Checks across the dual pure-software flagship workspace
(QuantumVista Studio v9.0.0 = 26 C++20 engines + QShield PQC Enterprise v2.0.0 = 7 engines = 33):

  1. Every relative Markdown link `[...](path)` and image `![...](path)` in the root READMEs
     (`README.md`, `README_EN.md`), root governance docs (`SECURITY.md`, `CONTRIBUTING.md`,
     `CHANGELOG.md`), `docs/*.md`, `.github/**/*.md`, and both sub-repo `README.md` + `docs/*.md`
     resolves to an existing file/dir (fenced code blocks and inline code are ignored).
  2. Zero stale references to retired `02-quantum-control-host` or superseded
     `AUDIT_REPORT_31/44/50_ENGINES` reports.
  3. Exact 1-to-1 parity between `cpp_core/*.cpp`, `cpp_core/build_native.py`, and
     `cpp_core/CMakeLists.txt` across BOTH repositories (26 + 7 = 33 C++20 engines).
  4. Exact version parity (`9.0.0` QuantumVista Studio / `2.0.0` QShield PQC Enterprise) across
     `pyproject.toml`, `__init__.py`, FastAPI `app.py`, sub-repo READMEs, both root READMEs
     (with language-switcher links), and root `docker-compose.yml`.
  5. Zero forbidden teaching/interview strings or legacy components inside BOTH `frontend/src/` trees.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

WORKSPACE = Path(__file__).resolve().parents[1]
QV_ROOT = WORKSPACE / "01-quantum-cloud-platform"
QS_ROOT = WORKSPACE / "02-pqc-security-platform"

QV_VERSION = "9.0.0"
QV_MINOR = "v9.0"
QV_ENGINES = 26
QS_VERSION = "2.0.0"
QS_MINOR = "v2.0"
QS_ENGINES = 7
TOTAL_ENGINES = QV_ENGINES + QS_ENGINES  # 33

STALE_DOC_TOKENS: tuple[str, ...] = (
    "AUDIT_REPORT_31_ENGINES",
    "AUDIT_REPORT_44_ENGINES",
    "AUDIT_REPORT_50_ENGINES",
    "02-quantum-control-host",
)

FORBIDDEN_UI_STRINGS: tuple[str, ...] = (
    "通俗白话",
    "求职赛道",
    "面试解说",
    "PlainVsPhysicsBanner",
    "IntuitionLabPage",
    "INTERVIEW_GUIDES",
)

FRONTEND_SCAN_EXTS: tuple[str, ...] = (".ts", ".tsx", ".js", ".jsx", ".css", ".html", ".json")

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+(?:\s+\"[^\"]*\")?)\)")
FENCE_RE = re.compile(r"^(```|~~~).*?^\1", re.DOTALL | re.MULTILINE)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
FASTAPI_CALL_RE = re.compile(r"FastAPI\((.*?)\)", re.DOTALL)


def strip_code(text: str) -> str:
    """Remove fenced code blocks and inline code spans (links inside them are not rendered)."""
    text = FENCE_RE.sub("", text)
    return INLINE_CODE_RE.sub("", text)


def iter_link_targets(text: str) -> list[str]:
    targets: list[str] = []
    for raw in LINK_RE.findall(strip_code(text)):
        target = raw.strip().split()[0].strip("<>")
        targets.append(target)
    return targets


def collect_markdown_files() -> list[Path]:
    candidates: list[Path] = []
    for name in ("README.md", "README_EN.md", "SECURITY.md", "CONTRIBUTING.md", "CHANGELOG.md"):
        p = WORKSPACE / name
        if p.is_file():
            candidates.append(p)
    gh = WORKSPACE / ".github"
    if gh.is_dir():
        candidates.extend(sorted(gh.rglob("*.md")))
    for base in (WORKSPACE, QV_ROOT, QS_ROOT):
        if base is not WORKSPACE:
            readme = base / "README.md"
            if readme.is_file():
                candidates.append(readme)
        docs_dir = base / "docs"
        if docs_dir.is_dir():
            candidates.extend(sorted(docs_dir.glob("*.md")))
    return candidates


def check_markdown_links() -> list[str]:
    errors: list[str] = []
    md_files = collect_markdown_files()
    checked = 0
    for md in md_files:
        text = md.read_text(encoding="utf-8", errors="replace")
        for stale_tok in STALE_DOC_TOKENS:
            if stale_tok in text:
                errors.append(f"Stale reference '{stale_tok}' in {md.relative_to(WORKSPACE).as_posix()}")
        for target in iter_link_targets(text):
            if target.startswith(("http://", "https://", "#", "mailto:", "file://", "data:")):
                continue
            target_no_anchor = unquote(target.split("#")[0].split("?")[0])
            if not target_no_anchor:
                continue
            resolved = (md.parent / target_no_anchor).resolve()
            checked += 1
            if not resolved.exists():
                errors.append(f"Broken link in {md.relative_to(WORKSPACE).as_posix()}: '{target}' -> {resolved}")
    print(f"  [LINKS] Checked {checked} relative links across {len(md_files)} Markdown files.")
    return errors


def check_cpp_build_parity() -> list[str]:
    errors: list[str] = []
    specs = [
        ("01-quantum-cloud-platform", QV_ROOT, QV_ENGINES),
        ("02-pqc-security-platform", QS_ROOT, QS_ENGINES),
    ]
    total_cpp = 0
    for name, root, expected_count in specs:
        cpp_dir = root / "cpp_core"
        if not cpp_dir.is_dir():
            errors.append(f"{name}: missing cpp_core directory")
            continue
        cpp_files = sorted(p.name for p in cpp_dir.glob("*.cpp"))
        total_cpp += len(cpp_files)
        if len(cpp_files) != expected_count:
            errors.append(f"{name}: expected {expected_count} .cpp engines in cpp_core/, found {len(cpp_files)}")
        build_txt = (cpp_dir / "build_native.py").read_text(encoding="utf-8")
        cmake_txt = (cpp_dir / "CMakeLists.txt").read_text(encoding="utf-8")
        for fn in cpp_files:
            if fn not in build_txt:
                errors.append(f"{name}: {fn} missing from cpp_core/build_native.py")
            if fn not in cmake_txt:
                errors.append(f"{name}: {fn} missing from cpp_core/CMakeLists.txt")
        print(
            f"  [CPP]   {name}: {len(cpp_files)}/{expected_count} .cpp engines matched in build_native.py & CMakeLists.txt"
        )
    if total_cpp != TOTAL_ENGINES:
        errors.append(f"Portfolio C++20 engine total mismatch: expected {TOTAL_ENGINES}, found {total_cpp}")
    return errors


def _check_fastapi_app_version(
    label: str,
    app_path: Path,
    expected_version: str,
    expected_title_token: str,
    stale_tokens: tuple[str, ...],
) -> list[str]:
    errors: list[str] = []
    rel = app_path.relative_to(WORKSPACE).as_posix()
    if not app_path.is_file():
        return [f"{label}: missing FastAPI app file {rel}"]
    text = app_path.read_text(encoding="utf-8")
    m = FASTAPI_CALL_RE.search(text)
    if not m:
        return [f"{label}: FastAPI(...) instantiation not found in {rel}"]
    block = m.group(1)
    has_explicit_ver = f'version="{expected_version}"' in block or f"version='{expected_version}'" in block
    has_dunder_ver = "version=__version__" in block and "__version__" in text
    if not (has_explicit_ver or has_dunder_ver):
        errors.append(f"{label}: {rel} FastAPI version does not bind to {expected_version}")
    if expected_title_token not in block:
        errors.append(f"{label}: {rel} FastAPI title/description missing '{expected_title_token}'")
    for stale in stale_tokens:
        if stale in block:
            errors.append(f"{label}: {rel} FastAPI block still references stale '{stale}'")
    return errors


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def check_version_parity() -> list[str]:
    errors: list[str] = []

    # QuantumVista Studio 9.0.0 parity
    qv_init = _read(QV_ROOT / "quantumvista" / "__init__.py")
    qv_toml = _read(QV_ROOT / "pyproject.toml")
    qv_readme = _read(QV_ROOT / "README.md")
    if f'__version__ = "{QV_VERSION}"' not in qv_init:
        errors.append(f"QuantumVista __init__.py version mismatch (expected {QV_VERSION})")
    if f'version = "{QV_VERSION}"' not in qv_toml:
        errors.append(f"QuantumVista pyproject.toml version mismatch (expected {QV_VERSION})")
    errors.extend(
        _check_fastapi_app_version(
            "QuantumVista",
            QV_ROOT / "quantumvista" / "cloud_api" / "app.py",
            QV_VERSION,
            QV_MINOR,
            ("v8.0", "v7.0", "v6.0"),
        )
    )
    if QV_VERSION not in qv_readme or QV_MINOR not in qv_readme:
        errors.append(f"01-quantum-cloud-platform/README.md missing {QV_VERSION} / {QV_MINOR}")
    for stale in ("v8.0", "8.0.0", "v7.0", "7.0.0", "v6.0", "6.0.0"):
        if stale in qv_readme:
            errors.append(f"01-quantum-cloud-platform/README.md still references stale {stale}")

    # QShield PQC Enterprise 2.0.0 parity
    qs_init = _read(QS_ROOT / "qshield" / "__init__.py")
    qs_toml = _read(QS_ROOT / "pyproject.toml")
    qs_readme = _read(QS_ROOT / "README.md")
    if f'__version__ = "{QS_VERSION}"' not in qs_init:
        errors.append(f"QShield __init__.py version mismatch (expected {QS_VERSION})")
    if f'version = "{QS_VERSION}"' not in qs_toml:
        errors.append(f"QShield pyproject.toml version mismatch (expected {QS_VERSION})")
    errors.extend(
        _check_fastapi_app_version(
            "QShield",
            QS_ROOT / "qshield" / "server" / "app.py",
            QS_VERSION,
            "QShield",
            ("v4.0", "v5.0", "QControlOS"),
        )
    )
    if not qs_readme:
        errors.append("02-pqc-security-platform/README.md is missing")
    else:
        if QS_VERSION not in qs_readme or QS_MINOR not in qs_readme:
            errors.append(f"02-pqc-security-platform/README.md missing {QS_VERSION} / {QS_MINOR}")
        for stale in ("v1.0.0", "QShield v1.0", "Enterprise v1.0"):
            if stale in qs_readme:
                errors.append(f"02-pqc-security-platform/README.md still references stale '{stale}'")

    # Root bilingual READMEs (Chinese flagship + English flagship) with language switchers
    for fname, switch_target in (("README.md", "README_EN.md"), ("README_EN.md", "README.md")):
        path = WORKSPACE / fname
        txt = _read(path)
        if not txt:
            errors.append(f"Root {fname} is missing")
            continue
        if QV_VERSION not in txt or QS_VERSION not in txt:
            errors.append(f"Root {fname} missing {QV_VERSION} and/or {QS_VERSION}")
        if f"({switch_target})" not in txt:
            errors.append(f"Root {fname} missing language-switcher link to {switch_target}")
        if str(TOTAL_ENGINES) not in txt:
            errors.append(f"Root {fname} does not mention the {TOTAL_ENGINES}-engine total")
        for stale in ("v8.0.0", "v1.0.0", "v7.0", "v6.0", "v5.0", "v4.0", "QControlOS"):
            if stale in txt:
                errors.append(f"Root {fname} still references stale '{stale}'")

    compose_path = WORKSPACE / "docker-compose.yml"
    if compose_path.is_file():
        compose_txt = compose_path.read_text(encoding="utf-8")
        for stale in (
            "02-quantum-control-host",
            "qcontrolos",
            "quantumvista-studio-v8",
            "quantumvista-cloud-v7",
            "quantumvista-cloud-v6",
            "v8.0.0",
            "v1.0.0",
        ):
            if stale in compose_txt:
                errors.append(f"Root docker-compose.yml still references stale token '{stale}'")
        for required in ("quantumvista-studio-v9", "qshield-pqc-enterprise", "02-pqc-security-platform", QV_VERSION, QS_VERSION):
            if required not in compose_txt:
                errors.append(f"Root docker-compose.yml missing required token '{required}'")
    else:
        errors.append("Root docker-compose.yml is missing")

    print(
        f"  [VER]   Checked QuantumVista {QV_VERSION} & QShield PQC {QS_VERSION} across pyproject.toml, "
        "__init__.py, app.py, sub-repo READMEs, README.md/README_EN.md, and docker-compose.yml."
    )
    return errors


def check_frontend_ui_hygiene() -> list[str]:
    errors: list[str] = []
    for name, root in [("01-quantum-cloud-platform", QV_ROOT), ("02-pqc-security-platform", QS_ROOT)]:
        src_dir = root / "frontend" / "src"
        if not src_dir.is_dir():
            errors.append(f"{name}: missing frontend/src directory")
            continue
        scanned = 0
        hits = 0
        for p in sorted(src_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(WORKSPACE).as_posix()
            for token in FORBIDDEN_UI_STRINGS:
                if token in p.name:
                    errors.append(f"Forbidden frontend filename in {rel}: matched '{token}'")
                    hits += 1
            if p.suffix.lower() not in FRONTEND_SCAN_EXTS:
                continue
            scanned += 1
            text = p.read_text(encoding="utf-8", errors="replace")
            for token in FORBIDDEN_UI_STRINGS:
                if token in text:
                    errors.append(f"Forbidden teaching/interview string '{token}' found in {rel}")
                    hits += 1
        print(f"  [UI]    {name}/frontend/src: scanned {scanned} files, {hits} forbidden string hits.")
    return errors


def main() -> None:
    print("=" * 90)
    print(f"  Pure-Software Portfolio Link, CMake/Build ({TOTAL_ENGINES}), Version & UI Hygiene Audit")
    print(f"  QuantumVista Studio v{QV_VERSION} ({QV_ENGINES}) + QShield PQC Enterprise v{QS_VERSION} ({QS_ENGINES})")
    print("=" * 90)
    errs = check_markdown_links() + check_cpp_build_parity() + check_version_parity() + check_frontend_ui_hygiene()
    if errs:
        for e in errs:
            print(f"  [ERROR] {e}")
        print(f"  [FAIL]  {len(errs)} issue(s) found.")
        sys.exit(1)
    print(
        f"  [PASS]  Zero broken links, {TOTAL_ENGINES}/{TOTAL_ENGINES} C++20 build/CMake parity, "
        f"v{QV_VERSION}/v{QS_VERSION} synced, 0 forbidden UI strings!"
    )
    print("=" * 90)


if __name__ == "__main__":
    main()
