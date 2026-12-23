"""Zero-noise extrapolation: exact folding, readout on every branch, fixed weights, shots honoured."""

import math

import numpy as np
import pytest

from quantumvista import QuantumCircuit
from quantumvista.statevector import GateOp
from quantumvista.verticals import compare_noise_and_zne, fold_circuit_globally, invert_gate

from numpy_reference import run_circuit
from test_circuit_gates import every_gate_circuit

GHZ_ECHO = QuantumCircuit(4).h(0).cx(0, 1).cx(1, 2).cx(2, 3).rz(0.3, 3).cx(2, 3).cx(1, 2).cx(0, 1).h(0)
QUIET = dict(gate_1q_error=0.0, gate_2q_error=0.0, readout_error=0.0, t1_us=1e12, t2_us=1e12)


def test_every_gate_is_undone_by_its_inverse():
    qc = every_gate_circuit()
    rng = np.random.default_rng(3)
    for op in qc.ops:
        if op.name == "iswap":
            with pytest.raises(ValueError):
                invert_gate(op)
            continue
        start = QuantumCircuit(qc.num_qubits)
        for q in range(qc.num_qubits):
            start.u3(*rng.uniform(-3, 3, 3), q)
        there_and_back = QuantumCircuit(qc.num_qubits)
        there_and_back.ops = start.ops + [op, invert_gate(op)]
        assert abs(np.vdot(run_circuit(start), run_circuit(there_and_back))) == pytest.approx(1.0, abs=1e-13), op


def test_folding_keeps_the_ideal_circuit():
    for lam in (1, 3, 5, 7):
        folded = fold_circuit_globally(GHZ_ECHO, lam)
        assert len(folded.ops) == lam * len(GHZ_ECHO.ops)
        assert np.max(np.abs(run_circuit(folded) - run_circuit(GHZ_ECHO))) < 1e-13
    for lam in (0, 2, -1):
        with pytest.raises(ValueError):
            fold_circuit_globally(GHZ_ECHO, lam)


def test_without_noise_every_branch_is_the_ideal_one():
    run = compare_noise_and_zne(GHZ_ECHO, shots=0, **QUIET)
    m = run["metrics"]
    assert m["noisy_tvd"] < 1e-9 and m["zne_tvd"] < 1e-9 and m["zne_parity_error"] < 1e-9


def test_readout_error_is_applied_at_every_scale_and_is_not_removed():
    run = compare_noise_and_zne(GHZ_ECHO, shots=0, **{**QUIET, "readout_error": 0.02})
    m = run["metrics"]
    assert m["noisy_tvd"] > 0.05
    assert m["zne_tvd"] == pytest.approx(m["noisy_tvd"], abs=1e-9)
    assert m["zne_parity"] == pytest.approx(m["noisy_parity"], abs=1e-9)  # T1 of 1e12 us is not quite zero
    assert m["noisy_parity"] == pytest.approx(m["ideal_parity"] * 0.96 ** 4, abs=1e-9)


def test_extrapolation_uses_the_fixed_weights():
    run = compare_noise_and_zne(GHZ_ECHO, shots=0, readout_error=0.0)
    parities = [s["parity"] for s in run["scales"]]
    m = run["metrics"]
    assert m["zne_parity"] == pytest.approx(15 / 8 * parities[0] - 5 / 4 * parities[1] + 3 / 8 * parities[2], abs=1e-12)
    assert parities[0] > parities[1] > parities[2] > 0  # more gates, more noise
    assert m["zne_parity_error"] < m["noisy_parity_error"] / 5  # gate noise alone extrapolates well here


def test_shots_are_sampled():
    a = compare_noise_and_zne(GHZ_ECHO, shots=2000, seed=1)
    b = compare_noise_and_zne(GHZ_ECHO, shots=2000, seed=2)
    exact = compare_noise_and_zne(GHZ_ECHO, shots=0)
    assert a["distribution"] != b["distribution"]
    for run in (a, b):
        for row in run["distribution"]:
            assert (row["noisy"] * 2000) == pytest.approx(round(row["noisy"] * 2000), abs=1e-9)
        assert run["metrics"]["noisy_tvd"] == pytest.approx(exact["metrics"]["noisy_tvd"], abs=0.05)


def test_openqasm_input_and_refusals():
    bell = 'OPENQASM 2.0; include "qelib1.inc"; qreg q[2]; h q[0]; cx q[0],q[1];'
    assert compare_noise_and_zne(bell)["num_qubits"] == 2
    for bad in ({"shots": -1}, {"gate_2q_error": 0.6}, {"readout_error": -0.1}, {"t1_us": 0.0},
                {"t2_us": 300.0}, {"gate_1q_ns": -1.0}):
        with pytest.raises(ValueError):
            compare_noise_and_zne(bell, **bad)
    with pytest.raises(ValueError):
        compare_noise_and_zne(QuantumCircuit(9).h(0))
    with pytest.raises(ValueError):
        compare_noise_and_zne(QuantumCircuit(2))
    with pytest.raises(ValueError):
        compare_noise_and_zne(QuantumCircuit(2).iswap(0, 1))
