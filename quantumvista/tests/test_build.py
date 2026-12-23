"""cpp_core/build_native.py must work wherever the project lies, also in a folder such as 中文 路径."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "cpp_core" / "build_native.py"
SOURCE = """
#if defined(_WIN32)
extern "C" __declspec(dllexport) int answer() { return 42; }
#else
extern "C" __attribute__((visibility("default"))) int answer() { return 42; }
#endif
"""


# No Windows code page holds the letters of the last name, so nothing may pass through one on the way to the compiler.
@pytest.mark.parametrize("folder", ["plain", "with space", "中文 路径", "中文 ภาษา é"])
def test_builds_in_any_folder(folder, tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("build_native_under_test", SCRIPT)
    build_native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_native)
    here, temp, out = (tmp_path / folder / name for name in ("cpp_core", "temp", "out"))
    here.mkdir(parents=True)
    temp.mkdir()
    (here / "one.cpp").write_text(SOURCE, encoding="utf-8")
    monkeypatch.setattr(build_native, "HERE", here)
    monkeypatch.setattr(build_native, "SOURCES", ["one.cpp"])
    monkeypatch.setattr(build_native.tempfile, "tempdir", str(temp))
    for name in ("TEMP", "TMP", "TMPDIR"):  # the compiler puts its own files there
        monkeypatch.setenv(name, str(temp))
    try:
        code = build_native.main(["--out", str(out)])
    except SystemExit as stop:
        assert stop.code == 2
        pytest.skip("no C++ compiler on this computer")
    assert code == 0
    call = "import ctypes, sys; print(ctypes.CDLL(sys.argv[1]).answer())"
    run = subprocess.run([sys.executable, "-c", call, str(out / build_native.library_name())], capture_output=True, text=True)
    assert run.stdout.strip() == "42", run.stderr
