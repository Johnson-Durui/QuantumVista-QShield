"""Scan source code and configuration for quantum-vulnerable and weak cryptography.

    from qshield.scanner.engine import scan_text, scan_path
    report = scan_path("path/to/project")

Every file that is not scanned is counted and named with the reason; there is
no silent limit. Comments are ignored, so prose about RSA is not a finding.
"""

from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

from .rules import PQC, QUANTUM, RULES

MAX_FILE_BYTES = 2 * 1024 * 1024
EXCLUDED_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache",
                 ".pytest_cache", "dist", "build", "target", ".idea", ".vscode"}
TEXT_SUFFIXES = {
    ".py", ".pyi", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".java", ".kt", ".kts", ".scala", ".c", ".h",
    ".cc", ".cpp", ".cxx", ".hpp", ".cs", ".rs", ".rb", ".php", ".swift", ".m", ".sh", ".bash", ".zsh", ".ps1",
    ".conf", ".cfg", ".cnf", ".ini", ".toml", ".yaml", ".yml", ".json", ".xml", ".properties", ".gradle", ".tf",
    ".tfvars", ".hcl", ".pem", ".crt", ".cer", ".key", ".pub", ".env", ".sql", ".lua", ".pl", ".r", ".dart",
}
TEXT_NAMES = {"dockerfile", "makefile", "sshd_config", "ssh_config", "nginx.conf", "httpd.conf", ".env", "jenkinsfile"}

HASH_COMMENT = {".py", ".pyi", ".sh", ".bash", ".zsh", ".rb", ".yaml", ".yml", ".toml", ".conf", ".cfg", ".cnf",
                ".ini", ".tf", ".tfvars", ".hcl", ".properties", ".r", ".pl", ".ps1", ".env", "dockerfile", "makefile",
                "sshd_config", "ssh_config"}
SLASH_COMMENT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".java", ".kt", ".kts", ".scala", ".c", ".h",
                 ".cc", ".cpp", ".cxx", ".hpp", ".cs", ".rs", ".php", ".swift", ".m", ".dart", ".tf", ".hcl", ".gradle"}


@dataclass
class Finding:
    file: str
    line: int
    rule: str
    algorithm: str
    severity: str
    advice: str
    text: str


@dataclass
class Report:
    root: str
    files_scanned: int = 0
    files_skipped: dict = field(default_factory=dict)   # reason -> count
    skipped_examples: dict = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    post_quantum_mentions: list[dict] = field(default_factory=list)

    @property
    def quantum_vulnerable(self) -> int:
        return sum(f.severity == QUANTUM for f in self.findings)

    def to_json(self) -> dict:
        d = asdict(self)
        d["summary"] = {"findings": len(self.findings), "quantum_vulnerable": self.quantum_vulnerable,
                        "weak": len(self.findings) - self.quantum_vulnerable}
        return d

    def skip(self, reason: str, name: str) -> None:
        self.files_skipped[reason] = self.files_skipped.get(reason, 0) + 1
        self.skipped_examples.setdefault(reason, [])
        if len(self.skipped_examples[reason]) < 5:
            self.skipped_examples[reason].append(name)


def _kind(name: str) -> str:
    low = name.lower()
    if low in TEXT_NAMES or low.startswith("dockerfile"):
        return "dockerfile" if low.startswith("dockerfile") else low
    return Path(low).suffix


def _code_lines(text: str, kind: str) -> Iterable[tuple[int, str]]:
    """Yields (line number, code without comments). Python docstrings count as comments."""
    hash_c = kind in HASH_COMMENT
    slash_c = kind in SLASH_COMMENT or kind in (".css",)
    in_block = False
    in_doc: str | None = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw
        if in_doc:
            if in_doc in line:
                line = line.split(in_doc, 1)[1]
                in_doc = None
            else:
                continue
        if kind in (".py", ".pyi"):
            stripped = line.lstrip()
            for q in ('"""', "'''"):
                if stripped.startswith(q):
                    rest = stripped[3:]
                    if q in rest:
                        line = rest.split(q, 1)[1]
                    else:
                        in_doc = q
                        line = ""
                    break
        if slash_c:
            out, i = [], 0
            while i < len(line):
                if in_block:
                    j = line.find("*/", i)
                    if j < 0:
                        i = len(line)
                        break
                    in_block, i = False, j + 2
                    continue
                if line.startswith("/*", i):
                    in_block, i = True, i + 2
                    continue
                if line.startswith("//", i) and not line[max(0, i - 1):i] == ":":  # keep URLs like https://
                    break
                out.append(line[i])
                i += 1
            line = "".join(out)
        if hash_c:
            m = re.match(r"^\s*#", line)
            if m:
                continue
            line = re.sub(r"\s+#(?![!{]).*$", "", line)
        if line.strip():
            yield n, line


def scan_text(text: str, filename: str = "snippet.txt", report: Report | None = None) -> Report:
    rep = report or Report(root=filename)
    kind = _kind(filename)
    for n, code in _code_lines(text, kind):
        seen: set[str] = set()
        for rule in RULES:
            if rule.algorithm in seen:
                continue
            if rule.pattern.search(code):
                seen.add(rule.algorithm)
                rep.findings.append(Finding(filename, n, rule.id, rule.algorithm, rule.severity, rule.advice,
                                            code.strip()[:200]))
        for m in PQC.finditer(code):
            rep.post_quantum_mentions.append({"file": filename, "line": n, "name": m.group(0)})
    rep.files_scanned += 1
    return rep


def scan_path(root: str | os.PathLike) -> Report:
    base = Path(root).resolve()
    if not base.exists():
        raise FileNotFoundError(f"no such file or folder: {root}")
    rep = Report(root=str(base))
    files = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file() or p.is_symlink())
    for path in files:
        rel = path.relative_to(base) if path != base else Path(path.name)
        if any(part in EXCLUDED_DIRS for part in rel.parts[:-1]):
            rep.skip("excluded folder", str(rel))
            continue
        if path.is_symlink():
            rep.skip("symbolic link (not followed)", str(rel))
            continue
        kind = _kind(path.name)
        if kind not in TEXT_SUFFIXES and kind not in TEXT_NAMES and kind != "dockerfile":
            rep.skip("not a source or configuration file type", str(rel))
            continue
        try:
            size = path.stat().st_size
        except OSError:
            rep.skip("unreadable", str(rel))
            continue
        if size > MAX_FILE_BYTES:
            rep.skip(f"larger than {MAX_FILE_BYTES // (1024 * 1024)} MB", str(rel))
            continue
        try:
            data = path.read_bytes()
        except OSError:
            rep.skip("unreadable", str(rel))
            continue
        if b"\x00" in data[:4096]:
            rep.skip("binary content", str(rel))
            continue
        scan_text(data.decode("utf-8", errors="replace"), str(rel).replace(os.sep, "/"), rep)
    return rep
