"""Builds the native library as part of `pip install`, unless one newer than its source is already there.

Set QUANTUMVISTA_SKIP_NATIVE_BUILD=1 to install the Python code only; every simulation then raises
NativeCoreUnavailable with instructions.
"""

import os
import platform
import subprocess
import sys
from pathlib import Path

from setuptools import setup
from setuptools.command.bdist_wheel import bdist_wheel
from setuptools.command.build_py import build_py
from setuptools.dist import Distribution

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "cpp_core"))
from build_native import library_name  # noqa: E402


def up_to_date(lib: Path) -> bool:
    sources = [p for p in (HERE / "cpp_core").rglob("*") if p.is_file() and p.suffix in {".cpp", ".hpp", ".h", ".py"}]
    return lib.is_file() and lib.stat().st_mtime >= max(p.stat().st_mtime for p in sources)


class BuildWithNative(build_py):
    def run(self):
        lib = HERE / "quantumvista" / "_native" / library_name()
        if not up_to_date(lib) and os.environ.get("QUANTUMVISTA_SKIP_NATIVE_BUILD") != "1":
            rc = subprocess.call([sys.executable, str(HERE / "cpp_core" / "build_native.py")])
            if rc != 0:
                raise SystemExit("QuantumVista's native library could not be built (see the message above). "
                                 "Set QUANTUMVISTA_SKIP_NATIVE_BUILD=1 to install without it.")
        super().run()


class BinaryDistribution(Distribution):
    def has_ext_modules(self):  # asked before the library is built, and decides whether the wheel is named after the system
        return os.environ.get("QUANTUMVISTA_SKIP_NATIVE_BUILD") != "1" or (HERE / "quantumvista" / "_native" / library_name()).is_file()


class PlatformWheel(bdist_wheel):
    """The library is loaded with ctypes: one wheel per platform, any Python 3."""

    def get_tag(self):
        _, _, plat = super().get_tag()
        if sys.platform == "darwin":  # one processor type, and the system version the library was built for
            version = os.environ.get("MACOSX_DEPLOYMENT_TARGET") or platform.mac_ver()[0]
            plat = f"macosx_{version.split('.')[0]}_0_{platform.machine()}"
        return "py3", "none", plat


setup(cmdclass={"build_py": BuildWithNative, "bdist_wheel": PlatformWheel}, distclass=BinaryDistribution)
