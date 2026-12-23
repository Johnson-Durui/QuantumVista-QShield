"""Stabilizer engine: large GHZ states and random Clifford circuits against the state vector."""

import random

import numpy as np
import pytest

from quantumvista import QuantumCircuit
from quantumvista.native import NativeError
from quantumvista.runtime.batch_runtime import clifford_ops
from quantumvista.simulators.cpp_engine import run_stabilizer_shots_cpp

from numpy_reference import run_circuit


def test_ghz_state_of_1000_qubits():
    n = 1000
    ops = [("h", 0, -1), *(("cx", q, q + 1) for q in range(n - 1)), *(("measure", q, -1) for q in range(n))]
    samples = run_stabilizer_shots_cpp(n, ops, shots=400, seed=5)["samples"]
    assert np.all(samples == samples[:, :1])
    assert 140 < samples[:, 0].sum() < 260


@pytest.mark.parametrize("seed", range(8))
def test_random_clifford_circuits(seed):
    rng = random.Random(seed)
    n, shots = 5, 20_000
    qc = QuantumCircuit(n)
    for _ in range(40):
        name = rng.choice(("h", "s", "sdg", "x", "y", "z", "cx", "cz"))
        getattr(qc, name)(*rng.sample(range(n), 2 if name in ("cx", "cz") else 1))
    want = np.abs(run_circuit(qc)) ** 2
    samples = run_stabilizer_shots_cpp(n, clifford_ops(qc) + [("measure", q, -1) for q in range(n)], shots, seed)["samples"]
    got = np.bincount(samples @ (1 << np.arange(n)), minlength=2 ** n) / shots
    assert not got[want < 1e-12].any()  # an impossible outcome never appears
    assert np.max(np.abs(got - want)) < 5 * (0.25 / shots) ** 0.5


def test_bad_input_is_refused():
    for ops in ([("h", 2, -1)], [("cx", 0, 0)], [("cx", 0, 5)], [("measure", -1, -1)]):
        with pytest.raises(NativeError):
            run_stabilizer_shots_cpp(2, ops, shots=1)
    with pytest.raises(ValueError):
        run_stabilizer_shots_cpp(2, [("t", 0, -1)], shots=1)
