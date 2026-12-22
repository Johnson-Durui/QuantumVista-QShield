"""Build the QuantumVista native library from source.

    python cpp_core/build_native.py                 # portable build, runs on any x86-64 or ARM64 CPU
    python cpp_core/build_native.py --native        # tuned for this CPU (may use AVX2; not portable)
    python cpp_core/build_native.py --openmp        # use several threads (Monte Carlo, large state vectors)
    python cpp_core/build_native.py --sanitize address,undefined   # GCC/Clang only
    python cpp_core/build_native.py --strict        # treat warnings as errors

The library lands inside the Python package, where `quantumvista` looks for it:
    quantumvista/_native/quantumvista_core.dll        (Windows)
    quantumvista/_native/libquantumvista_core.so      (Linux)
    quantumvista/_native/libquantumvista_core.dylib   (macOS)
Set QUANTUMVISTA_LIB to use a library somewhere else.

Compilers: MSVC 2022 (found through vswhere), or g++/clang++ (or $CXX).
Standard library only; no CMake needed (CMakeLists.txt is an alternative).
"""

from __future__ import annotations

import argparse
import locale
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE_NATIVE_DIR = HERE.parent / "quantumvista" / "_native"
SOURCES = [
    "statevector_avx2.cpp",
    "stabilizer_bitpacked.cpp",
    "mps_engine.cpp",
    "pqc_ntt_engine.cpp",
    "surface_qec_engine.cpp",
    "spacetime_qec_engine.cpp",
    "qldpc_bposd_engine.cpp",
    "density_matrix_engine.cpp",
    "vqa_gradient_engine.cpp",
    "mpo_noisy_engine.cpp",
    "pauli_twirling_engine.cpp",
    "dmrg_and_tebd_engine.cpp",
    "fermion_fci_davidson.cpp",
    "magic_state_distill_engine.cpp",
    "bosonic_gkp_cat_engine.cpp",
    "rydberg_neutral_atom_engine.cpp",
    "fermion_hubbard_trotter.cpp",
    "floquet_time_crystal_engine.cpp",
    "quantum_boltzmann_qbm.cpp",
    "bose_hubbard_boson_sampling.cpp",
    "topological_majorana_braiding.cpp",
    "tensor_network_peps_2d.cpp",
    "quantum_chemistry_uccsd_engine.cpp",
    "qec_neural_mwpm_fusion.cpp",
    "quantum_annealing_spin_glass.cpp",
    "shor_ecdlp_grover_engine.cpp",
    "shor_ecdlp.cpp",
]

NO_COMPILER = (
    "No C++20 compiler was found, so the QuantumVista library cannot be built.\n"
    "Install one of these and run the command again:\n"
    "  Windows: Visual Studio 2022 Build Tools with 'Desktop development with C++'\n"
    "  Linux:   GCC 11 or newer (apt install g++) or Clang 14 or newer\n"
    "  macOS:   the Xcode command line tools (xcode-select --install)"
)


def library_name(system: str | None = None) -> str:
    system = system or platform.system()
    if system == "Windows":
        return "quantumvista_core.dll"
    if system == "Darwin":
        return "libquantumvista_core.dylib"
    return "libquantumvista_core.so"


def _decode(raw: bytes | None) -> str:
    """Compiler output may be in the console code page (e.g. GBK on Chinese Windows)."""
    if not raw:
        return ""
    for enc in ("utf-8", locale.getpreferredencoding(False), "mbcs" if os.name == "nt" else "latin-1"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def _run(cmd: list[str] | str, *, shell: bool = False, cwd: Path | None = None) -> tuple[int, str]:
    res = subprocess.run(cmd, shell=shell, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return res.returncode, _decode(res.stdout)


def _find_vcvars64() -> Path | None:
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    vswhere = Path(pf86) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if vswhere.is_file():
        code, out = _run([str(vswhere), "-latest", "-products", "*", "-requires",
                          "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"])
        if code == 0:
            for line in out.splitlines():
                cand = Path(line.strip()) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
                if line.strip() and cand.is_file():
                    return cand
    for base in (Path(pf86) / "Microsoft Visual Studio", Path(r"C:\Program Files\Microsoft Visual Studio")):
        for year in ("2022", "2019"):
            for edition in ("BuildTools", "Community", "Professional", "Enterprise"):
                cand = base / year / edition / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
                if cand.is_file():
                    return cand
    return None


def _build_msvc(args: argparse.Namespace, out: Path, workdir: Path) -> str:
    flags = ["/nologo", "/utf-8", "/std:c++20", "/EHsc", "/permissive-", "/W4", "/LD"]
    flags += ["/Od", "/Zi"] if args.debug else ["/O2"]
    if args.native:
        flags.append("/arch:AVX2")
    if args.openmp:
        flags.append("/openmp")
    if args.strict:
        flags.append("/WX")
    if args.sanitize:
        flags.append("/fsanitize=address")
    srcs = " ".join(f'"{HERE / s}"' for s in SOURCES)
    cl_line = f'cl {" ".join(flags)} /I"{HERE}" {srcs} /Fe:"{out}" /Fo:"{workdir}\\\\"'
    if shutil.which("cl"):
        code, text = _run(cl_line, shell=True, cwd=workdir)
    else:
        vcvars = _find_vcvars64()
        if vcvars is None:
            raise FileNotFoundError
        bat = workdir / "build.bat"
        bat.write_text(f'@echo off\r\ncall "{vcvars}" >nul\r\n{cl_line}\r\n', encoding="utf-8")
        code, text = _run(["cmd.exe", "/c", str(bat)], cwd=workdir)
    if code != 0:
        raise RuntimeError(f"MSVC build failed (exit {code}):\n{text}")
    if any(" warning C" in ln for ln in text.splitlines()):
        # cl echoes each source file name; everything else (warnings and their notes) is worth showing
        names = set(SOURCES)
        print("\n".join(ln for ln in text.splitlines() if ln.strip() and ln.strip() not in names))
    return "msvc " + " ".join(flags)


def _gnu_compiler() -> str | None:
    env = os.environ.get("CXX")
    if env and shutil.which(env.split()[0]):
        return env
    for name in ("g++", "clang++", "c++"):
        if shutil.which(name):
            return name
    return None


def _build_gnu(args: argparse.Namespace, out: Path, cxx: str) -> str:
    system = platform.system()
    flags = ["-std=c++20", "-fPIC", "-fvisibility=hidden", "-Wall", "-Wextra", f"-I{HERE}"]
    flags += ["-O1", "-g", "-fno-omit-frame-pointer"] if (args.debug or args.sanitize) else ["-O2"]
    if args.native:
        flags.append("-march=native")
    if args.openmp:
        flags += ["-Xpreprocessor", "-fopenmp"] if system == "Darwin" else ["-fopenmp"]
    if args.strict:
        flags.append("-Werror")
    if args.sanitize:
        flags += [f"-fsanitize={args.sanitize}", "-fno-sanitize-recover=all"]
    flags.append("-dynamiclib" if system == "Darwin" else "-shared")
    if system == "Windows":
        flags += ["-static-libgcc", "-static-libstdc++"]
    libs = ["-lomp"] if (args.openmp and system == "Darwin") else []
    cmd = cxx.split() + flags + [str(HERE / s) for s in SOURCES] + ["-o", str(out)] + libs
    code, text = _run(cmd)
    if code != 0:
        raise RuntimeError(f"Build failed (exit {code}):\n{text}")
    if text.strip():
        print(text)
    return f"{cxx} " + " ".join(flags)


def build(args: argparse.Namespace) -> Path:
    out_dir = Path(args.out).resolve() if args.out else PACKAGE_NATIVE_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / library_name()
    use_msvc = platform.system() == "Windows" and args.compiler in ("auto", "msvc")
    with tempfile.TemporaryDirectory(prefix="quantumvista-build-") as tmp:
        tmp_out = Path(tmp) / out.name
        try:
            if use_msvc:
                try:
                    how = _build_msvc(args, tmp_out, Path(tmp))
                except FileNotFoundError:
                    if args.compiler == "msvc":
                        raise
                    cxx = _gnu_compiler()
                    if cxx is None:
                        raise
                    how = _build_gnu(args, tmp_out, cxx)
            else:
                cxx = _gnu_compiler() if args.compiler in ("auto", "gcc", "clang") else None
                if args.compiler == "gcc":
                    cxx = "g++"
                elif args.compiler == "clang":
                    cxx = "clang++"
                if cxx is None or not shutil.which(cxx.split()[0]):
                    raise FileNotFoundError
                how = _build_gnu(args, tmp_out, cxx)
        except FileNotFoundError:
            print(NO_COMPILER, file=sys.stderr)
            raise SystemExit(2)
        try:
            shutil.copy2(tmp_out, out)
        except PermissionError as exc:
            raise RuntimeError(f"Could not replace {out}: a running Python process probably has it loaded. "
                               "Close that process and build again.") from exc
    print(f"Built {out} ({out.stat().st_size:,} bytes)")
    print(f"  with: {how}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the QuantumVista native library.")
    ap.add_argument("--native", action="store_true", help="optimise for this CPU (not portable)")
    ap.add_argument("--openmp", action="store_true", help="use OpenMP threads")
    ap.add_argument("--debug", action="store_true", help="debug build")
    ap.add_argument("--strict", action="store_true", help="warnings are errors")
    ap.add_argument("--sanitize", default="", help="e.g. address,undefined (GCC/Clang); 'address' with MSVC")
    ap.add_argument("--compiler", default="auto", choices=["auto", "msvc", "gcc", "clang"])
    ap.add_argument("--out", default="", help="output folder (default: the package's _native folder)")
    args = ap.parse_args(argv)
    try:
        build(args)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
