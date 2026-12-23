"""Build the QShield native library from source.

    python cpp_core/build_native.py                 # portable build, all CPUs
    python cpp_core/build_native.py --native        # tuned for this CPU (may use AVX2)
    python cpp_core/build_native.py --openmp        # parallel tree building in SLH-DSA
    python cpp_core/build_native.py --sanitize address,undefined   # GCC/Clang only
    python cpp_core/build_native.py --strict        # treat warnings as errors

The library lands inside the Python package, where `qshield` looks for it:
    qshield/_native/qshield_pqc_core.dll        (Windows)
    qshield/_native/libqshield_pqc_core.so      (Linux)
    qshield/_native/libqshield_pqc_core.dylib   (macOS)

Compilers: MSVC 2022 (found through vswhere), or g++/clang++ (or $CXX).
Standard library only; no CMake needed.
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
PACKAGE_NATIVE_DIR = HERE.parent / "qshield" / "_native"
SOURCES = [
    "keccak_and_aes_gcm.cpp",
    "sha2_and_hash_api.cpp",
    "ml_kem_fips203.cpp",
    "ml_dsa_fips204.cpp",
    "slh_dsa_fips205.cpp",
    "hybrid_envelope_engine.cpp",
    "bitcoin_secp256k1.cpp",
]

NO_COMPILER = (
    "No C++20 compiler was found, so the QShield library cannot be built.\n"
    "Install one of these and run the command again:\n"
    "  Windows: Visual Studio 2022 Build Tools with 'Desktop development with C++'\n"
    "  Linux:   GCC 11 or newer (apt install g++) or Clang 14 or newer\n"
    "  macOS:   the Xcode command line tools (xcode-select --install)\n"
    "Or install a release wheel from GitHub, which already contains the library."
)


def library_name(system: str | None = None) -> str:
    system = system or platform.system()
    if system == "Windows":
        return "qshield_pqc_core.dll"
    if system == "Darwin":
        return "libqshield_pqc_core.dylib"
    return "libqshield_pqc_core.so"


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


def _run(cmd: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None) -> tuple[int, str]:
    res = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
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


def _msvc_environment() -> dict[str, str]:
    """The environment in which cl runs: the present one, or the one Visual Studio's own script sets up.

    build_native then starts cl itself. A batch file would have to be written in the console's code page,
    and a folder such as 项目 would not survive that.
    """
    if shutil.which("cl"):
        return dict(os.environ)
    vcvars = _find_vcvars64()
    if vcvars is None:
        raise FileNotFoundError
    # /u: the list of variables comes back in UTF-16, whatever the code page is
    res = subprocess.run(f'cmd.exe /u /d /s /c "call "{vcvars}" >nul 2>nul && set"', stdout=subprocess.PIPE)
    lines = res.stdout.decode("utf-16-le", errors="replace").splitlines()
    env = {name.upper(): value for name, eq, value in (line.partition("=") for line in lines) if name and eq}
    if not shutil.which("cl", path=env.get("PATH", "")):
        raise FileNotFoundError
    return env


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
    env = _msvc_environment()
    cmd = [shutil.which("cl", path=env.get("PATH")), *flags, *(str(HERE / s) for s in SOURCES), "bcrypt.lib", f"/Fe:{out}", f"/Fo:{workdir}\\"]
    code, text = _run(cmd, cwd=workdir, env=env)
    if code != 0:
        raise RuntimeError(f"MSVC build failed (exit {code}):\n{text}")
    warnings = [ln for ln in text.splitlines() if " warning C" in ln]
    if warnings:
        print("\n".join(warnings))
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
    flags = ["-std=c++20", "-fPIC", "-fvisibility=hidden", "-Wall", "-Wextra"]
    flags += ["-O1", "-g", "-fno-omit-frame-pointer"] if (args.debug or args.sanitize) else ["-O2"]
    if args.native:
        flags.append("-march=native")
    if args.openmp:
        flags.append("-fopenmp")
    if args.strict:
        flags.append("-Werror")
    if args.sanitize:
        flags += [f"-fsanitize={args.sanitize}", "-fno-sanitize-recover=all"]
    if system == "Darwin":
        flags.append("-dynamiclib")
    else:
        flags.append("-shared")
    libs = ["-lbcrypt"] if system == "Windows" else []
    if system == "Windows":
        flags += ["-static-libgcc", "-static-libstdc++"]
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
    with tempfile.TemporaryDirectory(prefix="qshield-build-") as tmp:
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
        shutil.copy2(tmp_out, out)
    print(f"Built {out} ({out.stat().st_size:,} bytes)")
    print(f"  with: {how}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the QShield native library.")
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
