"""The four engines behind `run_qasm` agree with each other and with NumPy."""

import math

import numpy as np
import pytest

from quantumvista import QuantumCircuit, to_qasm2
from quantumvista.native import NativeError
from quantumvista.runner import run_qasm

from numpy_reference import run_circuit


def ghz(n: int) -> str:
    qc = QuantumCircuit(n).h(0)
    for q in range(n - 1):
        qc.cx(q, q + 1)
    return to_qasm2(qc)


def test_statevector_and_density_matrix_without_noise_agree_with_numpy():
    qc = QuantumCircuit(4).ry(0.3, 0).cx(0, 1).crz(0.8, 1, 2).h(3).cp(1.1, 3, 0).ccx(0, 3, 2)
    p = np.abs(run_circuit(qc)) ** 2
    quiet = {"gate_1q_error": 0.0, "gate_2q_error": 0.0, "t1_us": 1e12, "t2_us": 1e12}
    for run in (run_qasm(to_qasm2(qc)), run_qasm(to_qasm2(qc), "density_matrix", noise=quiet)):
        got = np.zeros(16)
        for bits, value in run["probabilities"].items():
            got[int(bits, 2)] = value
        assert np.max(np.abs(got - p)) < 1e-9
        idx = np.arange(16)
        assert run["qubit_one_probabilities"] == pytest.approx([p[(idx >> q) & 1 == 1].sum() for q in range(4)], abs=1e-9)


def test_noise_and_readout_error():
    run = run_qasm(ghz(3), "density_matrix", shots=1000, noise={"readout_error": 0.05})
    assert run["state_fidelity_before_readout"] < 1.0
    assert sum(run["probabilities"].values()) == pytest.approx(1.0, abs=1e-9)
    assert run["probabilities"]["010"] > 0.0 and sum(run["counts"].values()) == 1000


def test_mps_and_stabilizer_run_wide_circuits():
    n = 60
    mps = run_qasm(ghz(n), "mps", chi_max=4)
    assert mps["discarded_weight"] == 0.0 and mps["probabilities_are"] == "exact"
    assert mps["qubit_one_probabilities"] == pytest.approx([0.5] * n, abs=1e-12)
    assert mps["bond_entanglement_entropy_bits"] == pytest.approx([1.0] * (n - 1), abs=1e-12)
    stab = run_qasm(ghz(n), "stabilizer", shots=500, seed=3)
    assert set(stab["counts"]) <= {"0" * n, "1" * n} and sum(stab["counts"].values()) == 500


def test_mps_matches_the_state_vector_on_a_line():
    qc = QuantumCircuit(6)
    for layer in range(4):
        for q in range(6):
            qc.ry(0.3 + 0.2 * q + layer, q).rz(0.1 * q - layer, q)
        for q in range(layer % 2, 5, 2):
            qc.cx(q, q + 1)
        qc.rzz(0.7, 2, 3).crx(0.4, 4, 5)
    exact = run_qasm(to_qasm2(qc))["qubit_one_probabilities"]
    assert run_qasm(to_qasm2(qc), "mps", chi_max=8)["qubit_one_probabilities"] == pytest.approx(exact, abs=1e-12)


@pytest.mark.parametrize("args", [
    (ghz(3), "gpu"),
    (ghz(3), "mps", 10),
    (ghz(3), "stabilizer", 0),
    (to_qasm2(QuantumCircuit(2).t(0)), "stabilizer", 10),
    (to_qasm2(QuantumCircuit(3).cx(0, 2)), "mps"),
    (to_qasm2(QuantumCircuit(2).u3(1, 2, 3, 0)), "mps"),
    (to_qasm2(QuantumCircuit(11).h(0)), "density_matrix"),
    (ghz(25), "statevector"),
    (ghz(3), "statevector", -1),
])
def test_what_an_engine_cannot_do_is_refused(args):
    with pytest.raises((ValueError, NativeError)):
        run_qasm(*args)
    with pytest.raises(ValueError):
        run_qasm(ghz(2), "statevector", noise={"readout_error": 0.1})
    with pytest.raises(ValueError):
        run_qasm(ghz(2), "density_matrix", noise={"readout_error": 0.7})
    with pytest.raises(ValueError):
        run_qasm(ghz(2), "density_matrix", noise={"colour": 1.0})
