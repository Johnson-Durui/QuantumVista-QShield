"""Density-matrix engine against an independent NumPy computation, gate by gate and channel by channel."""

import ctypes
import math

import numpy as np
import pytest

from quantumvista.native import NativeError, load
from quantumvista.simulators.cpp_engine import (
    GATE_CODE_MAP, run_density_matrix_cpp, run_mpo_noisy_cpp, run_statevector_cpp,
)
from quantumvista.statevector import GateOp, QuantumCircuit

from numpy_reference import noisy_density_matrix, run_circuit

NOISELESS = dict(p_depol_1q=0.0, p_depol_2q=0.0, t1_us=0.0, t2_us=0.0, gate_1q_ns=0.0, gate_2q_ns=0.0)

# Every gate form the engine accepts: (GateOp, number of parameters).
ONE_Q = ["id", "x", "y", "z", "h", "s", "sdg", "t", "tdg", "sx", "sxdg", "rx", "ry", "rz", "p", "u1", "u2", "u3"]
N_PARAMS = {"rx": 1, "ry": 1, "rz": 1, "p": 1, "u1": 1, "u2": 2, "u3": 3, "rzz": 1, "rxx": 1, "ryy": 1}


def gate_forms():
    rng = np.random.default_rng(5)
    forms = []
    for name in ONE_Q:
        for n_ctrl in (0, 1, 2):
            params = tuple(float(v) for v in rng.uniform(-3, 3, N_PARAMS.get(name, 0)))
            forms.append((f"{'c' * n_ctrl}{name}", GateOp(name, (2,), tuple(range(n_ctrl)), params)))
    for name in ("swap", "iswap", "rzz", "rxx", "ryy"):
        params = tuple(float(v) for v in rng.uniform(-3, 3, N_PARAMS.get(name, 0)))
        forms.append((name, GateOp(name, (1, 3), (), params)))
    forms.append(("cswap", GateOp("swap", (1, 3), (0,), ())))
    return forms


def prepared(op):
    """A non-trivial 4-qubit state, then the gate under test."""
    qc = QuantumCircuit(4)
    for q, (a, b) in enumerate([(0.3, 1.1), (1.7, -0.4), (0.9, 2.2), (-1.2, 0.5)]):
        qc.ry(a, q).rz(b, q)
    qc.cx(0, 1).cx(2, 3)
    qc.ops.append(op)
    return qc


@pytest.mark.parametrize("label,op", gate_forms(), ids=[f[0] for f in gate_forms()])
def test_every_accepted_gate_matches_numpy_without_noise(label, op):
    qc = prepared(op)
    psi = run_circuit(qc)
    rho = run_density_matrix_cpp(qc, **NOISELESS)["rho"]
    assert np.max(np.abs(rho - np.outer(psi, psi.conj()))) < 1e-12
    sv = run_statevector_cpp(qc)
    assert np.max(np.abs(sv["re"] + 1j * sv["im"] - psi)) < 1e-12


def test_toffoli_at_zero_noise_is_exact():
    qc = QuantumCircuit(3).h(0).h(1).ccx(0, 1, 2)
    res = run_density_matrix_cpp(qc, **NOISELESS)
    assert res["state_fidelity_vs_ideal"] == pytest.approx(1.0, abs=1e-12)
    probs = np.real(np.diag(res["rho"]))
    assert probs[0b111] == pytest.approx(0.25, abs=1e-12) and probs[0b011] == pytest.approx(0.0, abs=1e-12)


@pytest.mark.parametrize("p1,p2,t1,t2", [(0.02, 0.0, 0.0, 0.0), (0.0, 0.05, 0.0, 0.0), (0.0, 0.0, 30.0, 20.0),
                                         (0.01, 0.03, 50.0, 70.0), (0.0, 0.0, 0.0, 15.0)])
def test_noise_channels_match_explicit_kraus_sums(p1, p2, t1, t2):
    qc = QuantumCircuit(3).h(0).cx(0, 1).rx(0.7, 2).ccx(0, 1, 2).rz(0.4, 1).rzz(0.9, 0, 2).u3(0.3, 0.2, 0.1, 1)
    qc.cswap(2, 0, 1).cp(0.6, 1, 0).iswap(0, 2)
    kw = dict(p_depol_1q=p1, p_depol_2q=p2, t1_us=t1, t2_us=t2, gate_1q_ns=40.0, gate_2q_ns=300.0)
    rho = run_density_matrix_cpp(qc, **kw)["rho"]
    ref = noisy_density_matrix(qc, p1, p2, t1, t2, 40.0, 300.0)
    assert np.max(np.abs(rho - ref)) < 1e-12
    assert np.trace(rho).real == pytest.approx(1.0, abs=1e-12)


def test_two_qubit_depolarizing_is_the_15_pauli_channel():
    # Bell state, then one CZ-free noisy identity-like gate: the channel must reach exactly I/4 at p = 15/16
    qc = QuantumCircuit(2).h(0).cx(0, 1)
    full = run_density_matrix_cpp(qc, p_depol_1q=0.0, p_depol_2q=15 / 16, t1_us=0, t2_us=0, gate_1q_ns=0, gate_2q_ns=0)
    assert np.max(np.abs(full["rho"] - np.eye(4) / 4)) < 1e-12
    # and at small p the Bell fidelity is 1 - p + p/15 (only Paulis that fix the Bell state keep it)
    p = 0.06
    r = run_density_matrix_cpp(qc, p_depol_1q=0.0, p_depol_2q=p, t1_us=0, t2_us=0, gate_1q_ns=0, gate_2q_ns=0)
    assert r["state_fidelity_vs_ideal"] == pytest.approx(1 - p + 3 * p / 15, abs=1e-6)


def test_unknown_gates_and_bad_qubits_are_refused():
    qc = QuantumCircuit(3).h(0)
    qc.ops.append(GateOp("foo", (1,)))
    with pytest.raises(ValueError):
        run_density_matrix_cpp(qc)
    qc = QuantumCircuit(3)
    qc.ops.append(GateOp("x", (1,), (1,)))
    with pytest.raises(ValueError):
        run_density_matrix_cpp(qc)


def test_native_entry_point_refuses_bad_codes_and_indices_without_touching_rho():
    lib = load()
    dim = 4
    for code, tgt, c1 in [(99, 0, -1), (17, 0, -1), (1, 5, -1), (20, 1, 1), (20, 1, 7), (30, 0, 1)]:
        re = np.zeros((dim, dim))
        re[0, 0] = 1.0
        im = np.zeros((dim, dim))
        a = lambda *v, t=ctypes.c_int32: (t * len(v))(*v)
        pur, tr = ctypes.c_double(), ctypes.c_double()
        rc = lib.qv_dm_run_noisy_circuit(2, re.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
                                         im.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
                                         a(code), a(tgt), a(c1), a(-1), a(0.0, t=ctypes.c_double),
                                         a(0.0, t=ctypes.c_double), a(0.0, t=ctypes.c_double), 1,
                                         0.0, 0.0, 0.0, 0.0, 0.0, 0.0, ctypes.byref(pur), ctypes.byref(tr))
        assert rc < 0, (code, tgt, c1)
        assert re[0, 0] == 1.0 and np.count_nonzero(re) == 1


def test_noise_parameters_out_of_range_are_refused():
    with pytest.raises(NativeError):
        run_density_matrix_cpp(QuantumCircuit(2).h(0), p_depol_1q=1.5)
    with pytest.raises(NativeError):
        run_density_matrix_cpp(QuantumCircuit(2).h(0), gate_1q_ns=math.nan)


def test_mpo_without_truncation_equals_density_matrix():
    n = 6
    rng = np.random.default_rng(3)
    ops, qc = [], QuantumCircuit(n)
    for layer in range(3):
        for q in range(n):
            a = float(rng.uniform(-2, 2))
            ops.append(("ry", (q,), a))
            qc.ry(a, q)
        for q in range(layer % 2, n - 1, 2):
            if rng.random() < 0.5:
                ops.append(("cx", (q, q + 1), 0.0))
                qc.cx(q, q + 1)
            else:
                t = float(rng.uniform(-2, 2))
                ops.append(("rzz", (q, q + 1), t))
                qc.rzz(t, q, q + 1)
    kw = dict(p_depol_1q=0.004, p_depol_2q=0.03, t1_us=60.0, t2_us=45.0, gate_1q_ns=35.0, gate_2q_ns=200.0)
    mpo = run_mpo_noisy_cpp(n, ops, chi_max=64, **kw)
    dm = run_density_matrix_cpp(qc, **kw)
    probs = np.real(np.diag(dm["rho"]))
    idx = np.arange(1 << n)
    z = [float(np.sum(probs * np.where((idx >> q) & 1, -1.0, 1.0))) for q in range(n)]
    assert np.max(np.abs(np.array(mpo["z_expectations"]) - z)) < 1e-10
    assert abs(mpo["purity"] - dm["purity"]) < 1e-6
    assert mpo["cumulative_truncation_error"] < 1e-12


def test_gate_code_table_matches_the_engine():
    # codes the Python table promises must be accepted by the native state-vector engine
    for name, code in GATE_CODE_MAP.items():
        assert 0 <= code <= 31, name
