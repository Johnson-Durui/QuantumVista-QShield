"""
Dual-Repo Pure-Software Quantum Portfolio — 33-Engine Strict Audit & Telemetry Generator
========================================================================================
1. Compiles ALL 33 native C++20 engines (26 QuantumVista Studio v9.0 + 7 QShield PQC v2.0)
   individually under strict MSVC `/W4 /WX /utf-8 /O2 /arch:AVX2 /openmp /std:c++20 /EHsc /c`.
   MSVC discovery order: `cl.exe` already on PATH (e.g. GitHub Actions `ilammy/msvc-dev-cmd`)
   -> `vswhere.exe -latest` -> well-known VS 2022 BuildTools/Community/Professional/Enterprise paths.
2. Verifies the QShield engines stay zero-dependency (no OpenSSL / libsodium / libsecp256k1 / liboqs includes).
3. Runs a full Python AST static security & code-quality audit over every `.py` source file across
   both repositories (bare except, eval/exec, mutable defaults, os.system, subprocess shell=True).
4. Computes exact SLOC & file metrics (C++20 per engine, Python, TypeScript/React, test-function counts).
5. Exports a verbatim machine-readable report to `docs/AUDIT_REPORT_33_ENGINES.json`.

Usage:
    python scripts/audit_portfolio_strict.py            # full audit (requires MSVC)
    python scripts/audit_portfolio_strict.py --skip-cpp # AST + SLOC only (non-Windows / no MSVC)
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

WORKSPACE = Path(__file__).resolve().parents[1]
QV_ROOT = WORKSPACE / "01-quantum-cloud-platform"
QS_ROOT = WORKSPACE / "02-pqc-security-platform"
REPORT_PATH = WORKSPACE / "docs" / "AUDIT_REPORT_33_ENGINES.json"

QV_ENGINES = 26
QS_ENGINES = 7
EXPECTED_ENGINES = QV_ENGINES + QS_ENGINES  # 33
CL_FLAGS = "/nologo /utf-8 /W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /EHsc"
FORBIDDEN_CRYPTO_INCLUDES = re.compile(r"#\s*include\s*[<\"](openssl/|sodium|secp256k1|oqs/)", re.IGNORECASE)
SKIP_DIRS = {".venv", "venv", "node_modules", ".git", "__pycache__", "web_dist", "dist", ".pytest_cache", "data", "build"}


def find_vcvars64() -> Optional[Path]:
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if vswhere.is_file():
        try:
            res = subprocess.run(
                [str(vswhere), "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                 "-property", "installationPath"],
                capture_output=True, text=True, timeout=30,
            )
            inst = res.stdout.strip().splitlines()
            if inst:
                cand = Path(inst[0]) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
                if cand.is_file():
                    return cand
        except (OSError, subprocess.SubprocessError):
            pass
    for root in (r"C:\Program Files\Microsoft Visual Studio\2022", r"C:\Program Files (x86)\Microsoft Visual Studio\2022"):
        for edition in ("BuildTools", "Community", "Professional", "Enterprise"):
            cand = Path(root) / edition / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
            if cand.is_file():
                return cand
    return None


def _cl_version(prefix: str) -> str:
    res = subprocess.run(["cmd.exe", "/c", f"{prefix}cl 2>&1"], capture_output=True, text=True, errors="replace")
    first = (res.stdout or "").strip().splitlines()
    return first[0].strip() if first else "unknown"


def audit_cpp20_strict_w4_wx() -> Dict[str, Any]:
    cl_on_path = shutil.which("cl") is not None
    vc = None if cl_on_path else find_vcvars64()
    if not cl_on_path and vc is None:
        raise RuntimeError("MSVC not found: neither cl.exe on PATH nor vcvars64.bat (VS 2022) detected. Use --skip-cpp.")
    prefix = "" if cl_on_path else f'call "{vc}" >nul && '

    targets: List[tuple[str, Path]] = []
    for f in sorted((QV_ROOT / "cpp_core").glob("*.cpp")):
        targets.append(("01-quantum-cloud-platform", f))
    for f in sorted((QS_ROOT / "cpp_core").glob("*.cpp")):
        targets.append(("02-pqc-security-platform", f))

    t0 = time.perf_counter()
    results: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []
    tmp_dir = WORKSPACE / "scripts" / "_tmp_w4wx"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        for repo, cpp in targets:
            obj = tmp_dir / f"{repo}_{cpp.stem}.obj"
            bat = tmp_dir / "_one.bat"
            setup = "" if cl_on_path else f'call "{vc}" >nul\r\n'
            bat.write_text(
                f"@echo off\r\n{setup}"
                f'cl {CL_FLAGS} /I"{cpp.parent}" /c "{cpp}" /Fo:"{obj}"\r\n',
                encoding="utf-8",
            )
            t_one = time.perf_counter()
            res = subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True, errors="replace")
            out = (res.stdout + "\n" + res.stderr).strip()
            warn_lines = [ln for ln in out.splitlines() if re.search(r"\bwarning C\d{4}\b", ln)]
            passed = res.returncode == 0 and not warn_lines
            entry = {
                "repo": repo,
                "file": cpp.name,
                "passed": passed,
                "returncode": res.returncode,
                "warnings": len(warn_lines),
                "compile_sec": round(time.perf_counter() - t_one, 2),
                "output": "" if passed else out[-4000:],
            }
            results.append(entry)
            if not passed:
                failures.append(entry)
                print(f"  [FAIL] {repo}/cpp_core/{cpp.name}: {out[:300]}")
            else:
                print(f"  [PASS] {repo}/cpp_core/{cpp.name} ({entry['compile_sec']} s)")
            obj.unlink(missing_ok=True)
            bat.unlink(missing_ok=True)
    finally:
        for leftover in tmp_dir.glob("*"):
            leftover.unlink(missing_ok=True)
        tmp_dir.rmdir()

    qv_count = sum(1 for r, _ in targets if r.startswith("01"))
    qs_count = sum(1 for r, _ in targets if r.startswith("02"))
    return {
        "compiler": f"MSVC cl.exe ({CL_FLAGS.replace('/nologo ', '')})",
        "compiler_banner": _cl_version(prefix),
        "msvc_discovery": "cl.exe on PATH" if cl_on_path else str(vc),
        "total_engines": len(targets),
        "expected_engines": EXPECTED_ENGINES,
        "quantumvista_engines": qv_count,
        "qshield_engines": qs_count,
        "passed_engines": len(targets) - len(failures),
        "failed_engines": len(failures),
        "zero_warnings_all_33": len(failures) == 0 and len(targets) == EXPECTED_ENGINES,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "failures": failures,
        "files": [f"{r['repo']}/{r['file']}" for r in results],
        "per_engine": [{k: r[k] for k in ("repo", "file", "passed", "warnings", "compile_sec")} for r in results],
    }


def audit_zero_dependency_crypto() -> Dict[str, Any]:
    hits: List[Dict[str, Any]] = []
    files = sorted((QS_ROOT / "cpp_core").glob("*.[ch]*"))
    for f in files:
        if f.suffix not in (".cpp", ".h", ".hpp"):
            continue
        for i, ln in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if FORBIDDEN_CRYPTO_INCLUDES.search(ln):
                hits.append({"file": f.name, "line": i, "text": ln.strip()})
    cmake = (QS_ROOT / "cpp_core" / "CMakeLists.txt")
    cmake_txt = cmake.read_text(encoding="utf-8", errors="replace") if cmake.is_file() else ""
    links_openssl = bool(re.search(r"find_package\s*\(\s*OpenSSL|OpenSSL::|libcrypto|libssl|secp256k1\.lib|liboqs", cmake_txt))
    return {
        "scanned_files": [f.name for f in files if f.suffix in (".cpp", ".h", ".hpp")],
        "forbidden_include_hits": hits,
        "cmake_links_openssl": links_openssl,
        "zero_external_crypto_dependency": not hits and not links_openssl,
    }


def _iter_source_files(root: Path, exts: tuple[str, ...]) -> List[Path]:
    if not root.exists():
        return []
    out: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if fn.endswith(exts):
                out.append(Path(dirpath) / fn)
    return sorted(out)


def _sloc(path: Path) -> int:
    return sum(1 for ln in path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip())


def ast_findings_for(tree: ast.AST, repo: str, rel: str) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append({"repo": repo, "file": rel, "line": node.lineno, "kind": "bare_except"})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in list(node.args.defaults) + [x for x in node.args.kw_defaults if x is not None]:
                if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                    findings.append({"repo": repo, "file": rel, "line": node.lineno, "kind": "mutable_default_arg", "func": node.name})
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec"):
                findings.append({"repo": repo, "file": rel, "line": node.lineno, "kind": f"dangerous_call_{node.func.id}"})
            elif isinstance(node.func, ast.Attribute) and node.func.attr == "system":
                if isinstance(node.func.value, ast.Name) and node.func.value.id == "os":
                    findings.append({"repo": repo, "file": rel, "line": node.lineno, "kind": "os_system_call"})
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    findings.append({"repo": repo, "file": rel, "line": node.lineno, "kind": "subprocess_shell_true"})
    return findings


def audit_python_ast_and_sloc() -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    repo_stats: Dict[str, Any] = {}

    for name, root in [("01-quantum-cloud-platform", QV_ROOT), ("02-pqc-security-platform", QS_ROOT)]:
        py_files = _iter_source_files(root, (".py",))
        cpp_files = _iter_source_files(root / "cpp_core", (".cpp", ".hpp", ".h"))
        ts_files = _iter_source_files(root / "frontend" / "src", (".ts", ".tsx"))

        py_sloc = 0
        test_files = 0
        test_functions = 0
        for pf in py_files:
            rel = pf.relative_to(root).as_posix()
            src = pf.read_text(encoding="utf-8", errors="replace")
            py_sloc += sum(1 for ln in src.splitlines() if ln.strip())
            try:
                tree = ast.parse(src, filename=str(pf))
            except SyntaxError as exc:
                findings.append({"repo": name, "file": rel, "line": exc.lineno, "kind": "syntax_error", "detail": str(exc)})
                continue
            if rel.startswith("tests/"):
                test_files += 1
                test_functions += sum(
                    1 for n in ast.walk(tree)
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")
                )
            findings.extend(ast_findings_for(tree, name, rel))

        engine_sloc = {cf.name: _sloc(cf) for cf in cpp_files if cf.suffix == ".cpp"}
        cpp_sloc = sum(_sloc(cf) for cf in cpp_files)
        ts_sloc = sum(_sloc(tf) for tf in ts_files)
        repo_stats[name] = {
            "cpp_engines": len(engine_sloc),
            "cpp_files": len(cpp_files),
            "cpp_sloc": cpp_sloc,
            "cpp_engine_sloc": engine_sloc,
            "py_files": len(py_files),
            "py_test_files": test_files,
            "py_test_functions_static": test_functions,
            "py_sloc": py_sloc,
            "ts_tsx_files": len(ts_files),
            "ts_tsx_sloc": ts_sloc,
            "total_sloc": cpp_sloc + py_sloc + ts_sloc,
        }

    # Root portfolio tooling (scripts/ + launch_flagship.py) is held to the same AST standard.
    root_py = sorted((WORKSPACE / "scripts").glob("*.py")) + [p for p in [WORKSPACE / "launch_flagship.py"] if p.is_file()]
    for pf in root_py:
        rel = pf.relative_to(WORKSPACE).as_posix()
        try:
            tree = ast.parse(pf.read_text(encoding="utf-8", errors="replace"), filename=str(pf))
        except SyntaxError as exc:
            findings.append({"repo": "root", "file": rel, "line": exc.lineno, "kind": "syntax_error", "detail": str(exc)})
            continue
        findings.extend(ast_findings_for(tree, "root", rel))

    total_sloc = sum(v["total_sloc"] for v in repo_stats.values())
    return {
        "total_ast_findings": len(findings),
        "clean_ast_security_audit": len(findings) == 0,
        "rules": ["bare_except", "dangerous_call_eval/exec", "os_system_call", "mutable_default_arg", "subprocess_shell_true", "syntax_error"],
        "findings": findings,
        "python_files_audited": sum(v["py_files"] for v in repo_stats.values()) + len(root_py),
        "codebase_metrics": repo_stats,
        "combined_cpp_sloc": sum(v["cpp_sloc"] for v in repo_stats.values()),
        "combined_py_sloc": sum(v["py_sloc"] for v in repo_stats.values()),
        "combined_ts_tsx_sloc": sum(v["ts_tsx_sloc"] for v in repo_stats.values()),
        "combined_sloc": total_sloc,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="33-engine strict MSVC /W4 /WX + Python AST portfolio audit")
    ap.add_argument("--skip-cpp", action="store_true", help="skip the MSVC compile audit (AST/SLOC only)")
    ap.add_argument("--out", default=str(REPORT_PATH), help="report path (default docs/AUDIT_REPORT_33_ENGINES.json)")
    args = ap.parse_args()

    print("=" * 92)
    print(f"  Pure-Software Quantum Portfolio — {EXPECTED_ENGINES}-Engine Strict MSVC /W4 /WX & Python AST Audit")
    print(f"  QuantumVista Studio v9.0.0 ({QV_ENGINES}) + QShield PQC Enterprise v2.0.0 ({QS_ENGINES})")
    print("=" * 92)
    cpp_audit: Dict[str, Any] = {"skipped": True} if args.skip_cpp else audit_cpp20_strict_w4_wx()
    dep_audit = audit_zero_dependency_crypto()
    ast_audit = audit_python_ast_and_sloc()

    report = {
        "audit_suite": "Dual-Repo Pure-Software Quantum Portfolio v9.0 / v2.0 Strict Industrial Audit (33 C++20 engines)",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "logical_cpus": os.cpu_count(),
            "python": platform.python_version(),
        },
        "products": {
            "quantumvista_studio": {"version": "9.0.0", "cpp20_engines": QV_ENGINES, "port": 8765},
            "qshield_pqc_enterprise": {"version": "2.0.0", "cpp20_engines": QS_ENGINES, "port": 8788},
        },
        "cpp20_strict_w4_wx_audit": cpp_audit,
        "qshield_zero_dependency_audit": dep_audit,
        "python_ast_and_codebase_audit": ast_audit,
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("=" * 92)
    if not args.skip_cpp:
        print(f"  C++20 /W4 /WX : {cpp_audit['passed_engines']}/{cpp_audit['total_engines']} PASS "
              f"(expected {EXPECTED_ENGINES}, {cpp_audit['elapsed_sec']} s)")
    print(f"  Zero-dep PQC  : {'PASS' if dep_audit['zero_external_crypto_dependency'] else 'FAIL'} "
          f"({len(dep_audit['scanned_files'])} QShield cpp_core files)")
    print(f"  Python AST    : {ast_audit['total_ast_findings']} findings over {ast_audit['python_files_audited']} files | "
          f"Combined SLOC = {ast_audit['combined_sloc']:,d}")
    print(f"  Saved report  : {out}")
    print("=" * 92)
    failed = (
        (not args.skip_cpp and not cpp_audit["zero_warnings_all_33"])
        or not dep_audit["zero_external_crypto_dependency"]
        or not ast_audit["clean_ast_security_audit"]
    )
    if failed:
        for f in ast_audit["findings"][:50]:
            print(f"  [AST] {f}")
        sys.exit(1)


if __name__ == "__main__":
    main()
