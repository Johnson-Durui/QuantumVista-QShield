"""Command line: doctor, run, compile."""

import json

import pytest

from quantumvista import QuantumCircuit, from_qasm2, native, to_qasm2
from quantumvista.cli import main

GHZ = to_qasm2(QuantumCircuit(3).h(0).cx(0, 1).ccx(0, 1, 2))


@pytest.fixture
def circuit(tmp_path):
    path = tmp_path / "ghz.qasm"
    path.write_text(GHZ, encoding="utf-8")
    return str(path)


def test_doctor(capsys):
    assert main(["doctor", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["healthy"] and len(report["checks"]) >= 4 and all(c["ok"] for c in report["checks"])
    assert main(["doctor"]) == 0
    assert "all checks passed" in capsys.readouterr().out


def test_doctor_fails_without_the_library(monkeypatch, capsys):
    monkeypatch.setattr(native, "load_error", lambda: "no library: run cpp_core/build_native.py")
    assert main(["doctor"]) == 1
    out = capsys.readouterr().out
    assert "build_native.py" in out and "NOT healthy" in out


def test_run_and_compile(circuit, capsys):
    assert main(["run", circuit, "--shots", "500"]) == 0
    counts = dict(line.split() for line in capsys.readouterr().out.splitlines())
    assert set(counts) == {"000", "111"} and sum(map(int, counts.values())) == 500
    assert main(["compile", circuit, "--device", "heavy-hex-12", "--level", "2"]) == 0
    compiled = from_qasm2(capsys.readouterr().out)
    assert compiled.num_qubits == 12
    assert {op.label or op.name for op in compiled.ops} <= {"rz", "sx", "x", "cx"}


def test_errors_are_one_clear_line(circuit, tmp_path, capsys):
    bad = tmp_path / "bad.qasm"
    bad.write_text("qreg q[1]; warp q[0];", encoding="utf-8")
    for args in (["run", str(tmp_path / "missing.qasm")], ["run", str(bad)], ["run", circuit, "--shots", "-1"]):
        assert main(args) == 2
        err = capsys.readouterr().err
        assert err.startswith("error: ") and err.count("\n") == 1
