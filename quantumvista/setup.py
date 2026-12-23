"""Builds the native library as part of `pip install` (unless it is already there).

Set QUANTUMVISTA_SKIP_NATIVE_BUILD=1 to install the Python code only; every simulation then raises
NativeCoreUnavailable with instructions.
"""

import os
import subprocess
import sys
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py
from setuptools.dist import Distribution

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "cpp_core"))
from build_native import library_name  # noqa: E402

try:
    from wheel.bdist_wheel import bdist_wheel
except ImportError:  # pragma: no cover
    bdist_wheel = None


class BuildWithNative(build_py):
    def run(self):
        lib = HERE / "quantumvista" / "_native" / library_name()
        if not lib.is_file() and os.environ.get("QUANTUMVISTA_SKIP_NATIVE_BUILD") != "1":
            rc = subprocess.call([sys.executable, str(HERE / "cpp_core" / "build_native.py")])
            if rc != 0:
                raise SystemExit("QuantumVista's native library could not be built (see the message above). "
                                 "Set QUANTUMVISTA_SKIP_NATIVE_BUILD=1 to install without it.")
        super().run()


class BinaryDistribution(Distribution):
    def has_ext_modules(self):
        return (HERE / "quantumvista" / "_native" / library_name()).is_file()


cmdclass = {"build_py": BuildWithNative}
if bdist_wheel is not None:
    class PlatformWheel(bdist_wheel):
        """The library is loaded with ctypes: one wheel per platform, any Python 3."""
        def get_tag(self):
            _, _, plat = super().get_tag()
            return "py3", "none", plat
    cmdclass["bdist_wheel"] = PlatformWheel

setup(cmdclass=cmdclass, distclass=BinaryDistribution)
