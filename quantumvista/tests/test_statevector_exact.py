"""Native state-vector and stabilizer engines against the independent NumPy reference, and what they refuse."""

import ctypes
import math

import numpy as np
import pytest

from quantumvista import native
from quantumvista.native import NativeError
from quantumvista.simulators.cpp_engine import (
    pauli_expectation_cpp,
    run_stabilizer_shots_cpp,
    run_statevector_cpp,
)
from quantumvista.statevector import GateOp, QuantumCircuit

from numpy_reference import pauli_operator, run_circuit
from test_circuit_gates import every_gate_circuit, textbook_qft


def native_state(qc: QuantumCircuit) -> np.ndarray:
    r = run_statevector_cpp(qc)
    return np.asarray(r["re"]) + 1j * np.asarray(r["im"])


@pytest.mark.parametrize("n,x", [(1, 1), (4, 9), (8, 77), (12, 1234)])
def test_textbook_qft_runs_natively(n, x):
    size = 1 << n
    want = np.exp(2j * np.pi * x * np.arange(size) / size) / math.sqrt(size)
    assert np.max(np.abs(native_state(textbook_qft(n, x)) - want)) < 1e-12


def test_every_gate_matches_its_textbook_matrix():
    qc = every_gate_circuit()
    assert np.max(np.abs(native_state(qc) - run_circuit(qc))) < 1e-13


@pytest.mark.parametrize("seed", range(6))
def test_random_circuits(seed):
    rng = np.random.default_rng(100 + seed)
    n = int(rng.integers(3, 9))
    qc = QuantumCircuit(n)
    one = ["h", "x", "y", "z", "s", "sdg", "t", "tdg", "sx", "sxdg"]
    rot = ["rx", "ry", "rz", "p"]
    two = ["cx", "cy", "cz", "ch", "swap", "iswap"]
    two_rot = ["cp", "crx", "cry", "crz", "rzz", "rxx", "ryy"]
    for _ in range(120):
        a, b, c = (int(v) for v in rng.permutation(n)[:3])
        t = float(rng.uniform(-math.pi, math.pi))
        kind = rng.integers(5)
        if kind == 0:
            getattr(qc, one[rng.integers(len(one))])(a)
        elif kind == 1:
            getattr(qc, rot[rng.integers(len(rot))])(t, a)
        elif kind == 2:
            getattr(qc, two[rng.integers(len(two))])(a, b)
        elif kind == 3:
            getattr(qc, two_rot[rng.integers(len(two_rot))])(t, a, b)
        else:
            (qc.ccx if rng.integers(2) else qc.cswap)(a, b, c)
    psi = native_state(qc)
    assert np.max(np.abs(psi - run_circuit(qc))) < 1e-12
    for pauli in ("XYZ" + "I" * (n - 3), "Z" * n, "Y" + "I" * (n - 2) + "X"):
        want = float(np.real(np.vdot(psi, pauli_operator(pauli) @ psi)))
        assert abs(pauli_expectation_cpp(n, psi.real, psi.imag, pauli) - want) < 1e-12


def test_a_gate_on_a_qubit_that_does_not_exist_is_refused():
    qc = QuantumCircuit(3)
    qc.ops.append(GateOp("h", (7,)))
    with pytest.raises(ValueError):
        run_statevector_cpp(qc)
    qc = QuantumCircuit(3)
    qc.ops.append(GateOp("nonsense", (0,)))
    with pytest.raises(ValueError):
        run_statevector_cpp(qc)


@pytest.mark.parametrize("code,t,c1,c2,want", [
    (4, 3, -1, -1, native.ERR_QUBIT),    # H on qubit 3 of a 3-qubit state
    (4, -2, -1, -1, native.ERR_QUBIT),
    (20, 1, 1, -1, native.ERR_QUBIT),    # CX with control = target
    (20, 1, 5, -1, native.ERR_QUBIT),
    (99, 0, -1, -1, native.ERR_GATE),
])
def test_the_library_itself_checks_the_whole_circuit_before_touching_the_state(code, t, c1, c2, want):
    lib = native.load()
    re = np.zeros(8 + 2)      # guard cells behind the state
    im = np.zeros(8 + 2)
    re[0] = 1.0
    re[8:] = 7.0
    dp = ctypes.POINTER(ctypes.c_double)
    ip = ctypes.POINTER(ctypes.c_int32)
    codes = np.array([4, code], dtype=np.int32)
    tg = np.array([0, t], dtype=np.int32)
    k1 = np.array([-1, c1], dtype=np.int32)
    k2 = np.array([-1, c2], dtype=np.int32)
    zero = np.zeros(2)
    rc = lib.qv_sv_run_circuit(3, re.ctypes.data_as(dp), im.ctypes.data_as(dp), codes.ctypes.data_as(ip),
                                 tg.ctypes.data_as(ip), k1.ctypes.data_as(ip), k2.ctypes.data_as(ip),
                                 zero.ctypes.data_as(dp), zero.ctypes.data_as(dp), zero.ctypes.data_as(dp), 2)
    assert rc == want
    assert re[0] == 1.0 and np.all(re[1:8] == 0) and np.all(re[8:] == 7.0) and np.all(im == 0)


def test_stabilizer_engine_samples_ghz_and_refuses_bad_indices():
    ops = [("h", 0, -1), ("cx", 0, 1), ("cx", 1, 2), ("measure", 0, -1), ("measure", 1, -1), ("measure", 2, -1)]
    s = run_stabilizer_shots_cpp(3, ops, shots=400, seed=5)["samples"]
    assert np.all(s[:, 0] == s[:, 1]) and np.all(s[:, 1] == s[:, 2])
    assert 120 < int(s[:, 0].sum()) < 280
    with pytest.raises(NativeError):
        run_stabilizer_shots_cpp(4, [("h", 5000, -1), ("measure", 0, -1)])
    with pytest.raises(NativeError):
        run_stabilizer_shots_cpp(4, [("cx", 1, 1), ("measure", 0, -1)])
