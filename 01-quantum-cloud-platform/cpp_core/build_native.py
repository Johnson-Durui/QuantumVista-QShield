"""
自动编译 QuantumVista Studio v9.0 C++20 AVX2+FMA+OpenMP 异构量子仿真与密码破译核心动态库
(26 Engines -> quantumvista_core.dll / .so, strict /W4 /WX zero-warning build)
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = [
    ROOT / "statevector_avx2.cpp",
    ROOT / "stabilizer_bitpacked.cpp",
    ROOT / "mps_engine.cpp",
    ROOT / "pqc_ntt_engine.cpp",
    ROOT / "surface_qec_engine.cpp",
    ROOT / "spacetime_qec_engine.cpp",
    ROOT / "qldpc_bposd_engine.cpp",
    ROOT / "density_matrix_engine.cpp",
    ROOT / "vqa_gradient_engine.cpp",
    ROOT / "mpo_noisy_engine.cpp",
    ROOT / "pauli_twirling_engine.cpp",
    ROOT / "dmrg_and_tebd_engine.cpp",
    ROOT / "fermion_fci_davidson.cpp",
    ROOT / "magic_state_distill_engine.cpp",
    ROOT / "bosonic_gkp_cat_engine.cpp",
    ROOT / "rydberg_neutral_atom_engine.cpp",
    ROOT / "fermion_hubbard_trotter.cpp",
    ROOT / "floquet_time_crystal_engine.cpp",
    ROOT / "quantum_boltzmann_qbm.cpp",
    ROOT / "bose_hubbard_boson_sampling.cpp",
    ROOT / "topological_majorana_braiding.cpp",
    ROOT / "tensor_network_peps_2d.cpp",
    ROOT / "quantum_chemistry_uccsd_engine.cpp",
    ROOT / "qec_neural_mwpm_fusion.cpp",
    ROOT / "quantum_annealing_spin_glass.cpp",
    ROOT / "shor_ecdlp_grover_engine.cpp",
]


def find_vcvars64() -> Path | None:
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"),
        Path(r"C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"),
        Path(r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat"),
        Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat"),
        Path(r"C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat"),
        Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat"),
        Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"),
        Path(r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    vswhere = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
    if vswhere.is_file():
        res = subprocess.run(
            [str(vswhere), "-latest", "-products", "*", "-property", "installationPath"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip():
            cand = Path(res.stdout.strip().splitlines()[-1]) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
            if cand.is_file():
                return cand
    return None


def build() -> Path:
    system = platform.system()
    src_args = " ".join(f'"{s}"' for s in SOURCES)

    if system == "Windows":
        out_dll = ROOT / "quantumvista_core.dll"
        vcvars = find_vcvars64()
        if vcvars is not None:
            bat = ROOT / "_build_qv_msvc.bat"
            bat.write_text(
                f'@echo off\r\ncall "{vcvars}" >nul\r\n'
                f'cl /nologo /utf-8 /W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /EHsc /LD {src_args} /Fe:"{out_dll}" /Fo:"{ROOT}\\\\" \r\n',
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
                raise RuntimeError(f"MSVC 编译失败 (exit={res.returncode})")
            for pat in ("*.obj", "*.exp", "*.lib"):
                for p in ROOT.glob(pat):
                    p.unlink(missing_ok=True)
            print(f"[OK] Built QuantumVista v9.0 C++20 (/W4 /WX AVX2/FMA/OpenMP 26-Engine) core: {out_dll}")
            return out_dll

        gxx = shutil.which("g++") or shutil.which("clang++")
        if gxx:
            subprocess.run(
                [gxx, "-O3", "-std=c++20", "-fopenmp", "-mavx2", "-mfma", "-shared", *[str(s) for s in SOURCES], "-o", str(out_dll)],
                check=True,
            )
            return out_dll
        raise RuntimeError("未找到 MSVC BuildTools 或 g++/clang++ 编译器")

    out_so = ROOT / ("libquantumvista_core.dylib" if system == "Darwin" else "libquantumvista_core.so")
    gxx = shutil.which("g++") or shutil.which("clang++")
    if not gxx:
        raise RuntimeError("未找到 g++/clang++ 编译器")
    flags = ["-O3", "-std=c++20", "-fPIC", "-shared"]
    if system != "Darwin":
        flags.append("-fopenmp")
    if platform.machine().lower() in ("x86_64", "amd64"):
        flags.extend(["-mavx2", "-mfma"])
    subprocess.run([gxx, *flags, *[str(s) for s in SOURCES], "-o", str(out_so)], check=True)
    print(f"[OK] Built POSIX QuantumVista v4.0 C++20 core: {out_so}")
    return out_so


if __name__ == "__main__":
    build()
