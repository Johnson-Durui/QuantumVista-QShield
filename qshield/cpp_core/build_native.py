"""
自动编译量盾 QShield PQC Enterprise v2.0 C++20 密码与安全内核动态库
(7-Engine Zero-Dependency AVX2+FMA+OpenMP -> qshield_pqc_core.dll / .so / .dylib)
严格零告警模式: MSVC /W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /utf-8
Engine 7: Bitcoin secp256k1 / RFC 6979 ECDSA / BIP-340 Schnorr / BIP-360 P2QRH Hybrid PQC
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = [
    ROOT / "keccak_and_aes_gcm.cpp",
    ROOT / "ml_kem_fips203.cpp",
    ROOT / "ml_dsa_fips204.cpp",
    ROOT / "slh_dsa_fips205.cpp",
    ROOT / "hybrid_envelope_engine.cpp",
    ROOT / "threat_and_cbom_accel.cpp",
    ROOT / "bitcoin_secp256k1_pqc_engine.cpp",
]

MSVC_FLAGS = "/nologo /utf-8 /W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /EHsc /LD"


def _vswhere_vcvars() -> Path | None:
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    vswhere = Path(program_files_x86) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.is_file():
        return None
    try:
        res = subprocess.run(
            [str(vswhere), "-latest", "-products", "*", "-requires",
             "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in res.stdout.splitlines():
        cand = Path(line.strip()) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
        if line.strip() and cand.is_file():
            return cand
    return None


def find_vcvars64() -> Path | None:
    candidates = []
    for base in (r"C:\Program Files (x86)\Microsoft Visual Studio", r"C:\Program Files\Microsoft Visual Studio"):
        for year in ("2022", "2019"):
            for edition in ("BuildTools", "Community", "Professional", "Enterprise"):
                candidates.append(Path(base) / year / edition / "VC" / "Auxiliary" / "Build" / "vcvars64.bat")
    for c in candidates:
        if c.is_file():
            return c
    return _vswhere_vcvars()


def build() -> Path:
    system = platform.system()
    src_args = " ".join(f'"{s}"' for s in SOURCES)

    if system == "Windows":
        out_dll = ROOT / "qshield_pqc_core.dll"
        vcvars = find_vcvars64()
        if vcvars is not None:
            bat = ROOT / "_build_qs_msvc.bat"
            bat.write_text(
                f'@echo off\r\ncall "{vcvars}" >nul\r\n'
                f'cl {MSVC_FLAGS} {src_args} '
                f'bcrypt.lib /Fe:"{out_dll}" /Fo:"{ROOT}\\\\" \r\n',
                encoding="utf-8",
            )
            try:
                res = subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True)
            finally:
                if bat.exists():
                    bat.unlink()
            if res.returncode != 0:
                print(res.stdout)
                print(res.stderr, file=sys.stderr)
                raise RuntimeError(f"MSVC 严格 /W4 /WX 编译失败 (exit={res.returncode})")
            warnings = [ln for ln in res.stdout.splitlines() if " warning C" in ln]
            if warnings:
                print("\n".join(warnings))
                raise RuntimeError(f"MSVC 编译产生 {len(warnings)} 条告警（零告警策略）")
            for pat in ("*.obj", "*.exp", "*.lib"):
                for p in ROOT.glob(pat):
                    p.unlink(missing_ok=True)
            print(
                f"[OK] Built QShield PQC Enterprise v2.0 C++20 core: {len(SOURCES)}/{len(SOURCES)} engines, "
                f"0 warnings ({MSVC_FLAGS}): {out_dll}"
            )
            return out_dll

        gxx = shutil.which("g++") or shutil.which("clang++")
        if gxx:
            subprocess.run(
                [
                    gxx, "-O3", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                    "-fopenmp", "-mavx2", "-mfma", "-shared",
                    *[str(s) for s in SOURCES], "-lbcrypt", "-o", str(out_dll),
                ],
                check=True,
            )
            print(f"[OK] Built QShield PQC Enterprise v2.0 C++20 core (GCC/Clang, {len(SOURCES)} engines): {out_dll}")
            return out_dll
        raise RuntimeError("未找到 MSVC BuildTools 或 g++/clang++ 编译器")

    out_so = ROOT / ("libqshield_pqc_core.dylib" if system == "Darwin" else "libqshield_pqc_core.so")
    gxx = shutil.which("g++") or shutil.which("clang++")
    if not gxx:
        raise RuntimeError("未找到 g++/clang++ 编译器")
    flags = ["-O3", "-std=c++20", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared"]
    if system != "Darwin":
        flags.append("-fopenmp")
    if platform.machine().lower() in ("x86_64", "amd64"):
        flags.extend(["-mavx2", "-mfma"])
    subprocess.run([gxx, *flags, *[str(s) for s in SOURCES], "-o", str(out_so)], check=True)
    print(f"[OK] Built POSIX QShield PQC Enterprise v2.0 C++20 core ({len(SOURCES)} engines): {out_so}")
    return out_so


if __name__ == "__main__":
    build()
