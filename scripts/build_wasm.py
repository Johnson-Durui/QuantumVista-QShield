"""Compile the C++ cores to WebAssembly for the web page (site/wasm/).

    pip install ziglang==0.17.1
    python scripts/build_wasm.py

Zig ships a Clang that targets wasm32-wasi, so no Emscripten is needed. The
modules are single-threaded (no OpenMP) and use no SIMD, so every browser of
the last few years can run them. The exported functions are read from the
sources (QS_API in qshield_export.h, QV_API in the simulator files).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "wasm"
ZIG_VERSION = "0.17.1"

MODULES = {
    "qshield": {
        "sources": [ROOT / "qshield" / "cpp_core" / f for f in (
            "keccak_and_aes_gcm.cpp", "sha2_and_hash_api.cpp", "ml_kem_fips203.cpp", "ml_dsa_fips204.cpp",
            "slh_dsa_fips205.cpp", "hybrid_envelope_engine.cpp", "bitcoin_secp256k1.cpp")],
        "exports_from": [ROOT / "qshield" / "cpp_core" / "qshield_export.h"],
        "pattern": r"QS_API\s+int32_t\s+(qs_[a-z0-9_]+)\s*\(",
    },
    "spear": {
        "sources": [ROOT / "quantumvista" / "cpp_core" / "shor_ecdlp.cpp"],
        "exports_from": [ROOT / "quantumvista" / "cpp_core" / "shor_ecdlp.cpp"],
        "pattern": r"QV_API\s+int32_t\s+(qv_[a-z0-9_]+)\s*\(",
    },
}


def exports(spec: dict) -> list[str]:
    names: set[str] = set()
    for f in spec["exports_from"]:
        names.update(re.findall(spec["pattern"], f.read_text(encoding="utf-8")))
    return sorted(names)


def build(name: str, spec: dict) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{name}.wasm"
    cmd = [sys.executable, "-m", "ziglang", "c++", "-target", "wasm32-wasi", "-mexec-model=reactor",
           "-O3", "-std=c++20", "-fno-exceptions", "-fno-rtti", "-Wall", "-Wextra", "-s",
           *[f"-Wl,--export={e}" for e in exports(spec)], "-Wl,--export=malloc", "-Wl,--export=free",
           *[str(s) for s in spec["sources"]], "-o", str(out)]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print(res.stdout + res.stderr, file=sys.stderr)
        raise SystemExit(f"building {name}.wasm failed")
    if res.stderr.strip():
        print(res.stderr)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()[:16]
    print(f"{out.relative_to(ROOT)}: {out.stat().st_size:,} bytes, {len(exports(spec))} exports, sha256 {digest}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("modules", nargs="*", default=list(MODULES))
    args = ap.parse_args(argv)
    try:
        import ziglang  # noqa: F401
    except ImportError:
        print(f"Zig is needed: pip install ziglang=={ZIG_VERSION}", file=sys.stderr)
        return 2
    for name in args.modules:
        build(name, MODULES[name])
    return 0


if __name__ == "__main__":
    sys.exit(main())
