#!/usr/bin/env python3
"""
launch_flagship.py -- One-command launcher for the dual pure-software flagships
==============================================================================

    QuantumVista Studio v9.0.0      (26 C++20 engines)  -> http://127.0.0.1:8765
    QShield PQC Enterprise v2.0.0   (7 zero-dep engines) -> http://127.0.0.1:8788

Usage
-----
    python launch_flagship.py --check            # pre-flight: interpreters, DLLs, web_dist, ports, versions
    python launch_flagship.py --check --doctor   # ... plus run both `doctor` self-tests
    python launch_flagship.py --quantumvista     # start QuantumVista Studio only (:8765)
    python launch_flagship.py --qshield          # start QShield PQC Enterprise only (:8788)
    python launch_flagship.py --both             # start both, wait for health, Ctrl+C stops both cleanly
    python launch_flagship.py --both --open      # ... and open both consoles in the default browser

Each product is started with its own sub-repo virtual environment
(`<repo>/.venv/Scripts/python.exe` or `<repo>/.venv/bin/python`) when present,
falling back to the current interpreter. Standard library only.
"""

from __future__ import annotations

import argparse
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent


@dataclass
class Product:
    key: str
    name: str
    version: str
    engines: int
    repo: Path
    module: str
    port: int
    dll: str
    version_file: Path
    health_path: str = "/api/v1/health"
    process: Optional[subprocess.Popen] = field(default=None, repr=False)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


PRODUCTS = {
    "quantumvista": Product(
        key="quantumvista",
        name="QuantumVista Studio",
        version="9.0.0",
        engines=26,
        repo=ROOT / "01-quantum-cloud-platform",
        module="quantumvista",
        port=8765,
        dll="cpp_core/quantumvista_core.dll",
        version_file=ROOT / "01-quantum-cloud-platform" / "quantumvista" / "__init__.py",
    ),
    "qshield": Product(
        key="qshield",
        name="QShield PQC Enterprise",
        version="2.0.0",
        engines=7,
        repo=ROOT / "02-pqc-security-platform",
        module="qshield",
        port=8788,
        dll="cpp_core/qshield_pqc_core.dll",
        version_file=ROOT / "02-pqc-security-platform" / "qshield" / "__init__.py",
    ),
}


def _python_for(repo: Path) -> str:
    for cand in (repo / ".venv" / "Scripts" / "python.exe", repo / ".venv" / "bin" / "python"):
        if cand.is_file():
            return str(cand)
    return sys.executable


def _child_env() -> dict:
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return env


def _port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def _http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 (localhost only)
            return 200 <= resp.status < 300
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _status(ok: bool) -> str:
    return "PASS" if ok else "FAIL"


def check(products: List[Product], run_doctor: bool) -> bool:
    print("=" * 78)
    print("  Flagship pre-flight check")
    print("=" * 78)
    all_ok = True
    for p in products:
        print(f"\n[{p.name} v{p.version}]  repo={p.repo.relative_to(ROOT)}  port={p.port}")
        rows = []
        py = _python_for(p.repo)
        rows.append(("Python interpreter", Path(py).is_file() or py == sys.executable, py))
        dll_path = p.repo / p.dll
        so_path = dll_path.with_suffix(".so")
        rows.append(("Native C++20 core", dll_path.is_file() or so_path.is_file(), str(dll_path.relative_to(ROOT))))
        web = p.repo / "web_dist" / "index.html"
        rows.append(("Built web console (web_dist)", web.is_file(), str(web.relative_to(ROOT))))
        ver_txt = p.version_file.read_text(encoding="utf-8") if p.version_file.is_file() else ""
        m = re.search(r'__version__\s*=\s*"([^"]+)"', ver_txt)
        found = m.group(1) if m else "?"
        rows.append(("Package version", found == p.version, f"found {found}, expected {p.version}"))
        cpp_count = len(list((p.repo / "cpp_core").glob("*.cpp")))
        rows.append(("C++20 engine sources", cpp_count == p.engines, f"{cpp_count}/{p.engines} cpp_core/*.cpp"))
        busy = _port_in_use(p.port)
        rows.append((f"Port {p.port} free", not busy, "in use (already running?)" if busy else "available"))
        for label, ok, detail in rows:
            all_ok &= ok
            print(f"  [{_status(ok)}] {label:<32} {detail}")
        if run_doctor:
            print(f"  ... running `{p.module} doctor`")
            res = subprocess.run(
                [py, "-m", p.module, "doctor"], cwd=str(p.repo), env=_child_env(), capture_output=True, text=True,
                encoding="utf-8", errors="replace",
            )
            ok = res.returncode == 0
            all_ok &= ok
            tail = (res.stdout or res.stderr).strip().splitlines()[-3:]
            print(f"  [{_status(ok)}] {'doctor self-test':<32} exit={res.returncode}")
            for ln in tail:
                print(f"         {ln}")
    print("\n" + "=" * 78)
    print(f"  OVERALL: {_status(all_ok)}")
    print("=" * 78)
    return all_ok


def start(p: Product, host: str) -> None:
    if _port_in_use(p.port):
        raise RuntimeError(f"Port {p.port} is already in use -- is {p.name} already running? ({p.url})")
    py = _python_for(p.repo)
    cmd = [py, "-m", p.module, "serve", "--host", host, "--port", str(p.port)]
    print(f"[START] {p.name} v{p.version}: {' '.join(cmd)}  (cwd={p.repo.relative_to(ROOT)})")
    creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    p.process = subprocess.Popen(cmd, cwd=str(p.repo), env=_child_env(), creationflags=creationflags)


def wait_healthy(p: Product, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if p.process is not None and p.process.poll() is not None:
            print(f"[FAIL]  {p.name} exited early with code {p.process.returncode}")
            return False
        if _http_ok(p.url + p.health_path):
            print(f"[READY] {p.name} v{p.version} ({p.engines} C++20 engines) -> {p.url}  (API docs: {p.url}/docs)")
            return True
        time.sleep(0.5)
    print(f"[WARN]  {p.name} did not report healthy within {timeout:.0f}s ({p.url}{p.health_path})")
    return False


def stop(p: Product) -> None:
    proc = p.process
    if proc is None or proc.poll() is not None:
        return
    print(f"[STOP]  {p.name} (pid {proc.pid})")
    try:
        if os.name == "nt":
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            proc.send_signal(signal.SIGINT)
        proc.wait(timeout=8)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Launch QuantumVista Studio v9.0.0 (:8765) and/or QShield PQC Enterprise v2.0.0 (:8788).")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="pre-flight checks only (no servers started)")
    mode.add_argument("--quantumvista", action="store_true", help="start QuantumVista Studio on :8765")
    mode.add_argument("--qshield", action="store_true", help="start QShield PQC Enterprise on :8788")
    mode.add_argument("--both", action="store_true", help="start both products")
    ap.add_argument("--doctor", action="store_true", help="with --check: also run both doctor self-tests")
    ap.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1)")
    ap.add_argument("--open", action="store_true", help="open the web console(s) in the default browser")
    ap.add_argument("--health-timeout", type=float, default=60.0, help="seconds to wait for /api/v1/health")
    args = ap.parse_args(argv)

    if args.check:
        return 0 if check(list(PRODUCTS.values()), args.doctor) else 1

    selected = (
        [PRODUCTS["quantumvista"], PRODUCTS["qshield"]] if args.both
        else [PRODUCTS["quantumvista"]] if args.quantumvista
        else [PRODUCTS["qshield"]]
    )
    try:
        for p in selected:
            start(p, args.host)
        healthy = all([wait_healthy(p, args.health_timeout) for p in selected])
        if args.open and healthy:
            for p in selected:
                webbrowser.open(p.url)
        print("\nPress Ctrl+C to stop.")
        while all(p.process is not None and p.process.poll() is None for p in selected):
            time.sleep(1.0)
        exited = [p for p in selected if p.process is not None and p.process.poll() is not None]
        for p in exited:
            print(f"[EXIT]  {p.name} exited with code {p.process.returncode if p.process else '?'}")
        return 1 if exited else 0
    except KeyboardInterrupt:
        print("\n[CTRL+C] shutting down ...")
        return 0
    except RuntimeError as exc:
        print(f"[ERROR] {exc}")
        return 2
    finally:
        for p in reversed(selected):
            stop(p)


if __name__ == "__main__":
    sys.exit(main())
