"""Batch runs: engine choice, agreement between engines, and refusals."""

import pytest

from quantumvista import QuantumCircuit, to_qasm2
from quantumvista.runtime import execute_runtime_batch_pubs

BELL = to_qasm2(QuantumCircuit(2).h(0).cx(0, 1))
ROTATED = to_qasm2(QuantumCircuit(3).ry(0.4, 0).cx(0, 1).rx(1.1, 2).cp(0.7, 1, 2).h(2))


def test_each_circuit_goes_to_the_engine_that_fits():
    out = execute_runtime_batch_pubs([
        {"qasm": BELL, "shots": 4000},
        {"qasm": ROTATED, "shots": 4000},
        {"qasm": BELL, "noisy": True, "shots": 4000},
        {"qasm": BELL, "primitive": "estimator", "observables": ["ZZ", {"pauli": "XX", "coeff": 2.0}, "YY"]},
    ])
    assert [r["engine"] for r in out["results"]] == [
        "native_stabilizer_chp", "native_statevector", "native_density_matrix", "native_statevector"]
    assert out["compilations_reused"] == 2
    counts = out["results"][0]["counts"]
    assert set(counts) == {"00", "11"} and sum(counts.values()) == 4000 and abs(counts["00"] - 2000) < 300
    assert out["results"][3]["expectation_value"] == pytest.approx(1 + 2 - 1, abs=1e-12)
    assert 0.98 < out["results"][2]["noise"]["fidelity_with_ideal_state"] < 1.0


def test_engines_agree_on_expectation_values():
    observables = ["ZII", "IXY", "YZX", "XIZ", "YYI"]
    results = execute_runtime_batch_pubs([
        {"qasm": ROTATED, "primitive": "estimator", "observables": observables, "execution_mode": mode}
        for mode in ("statevector", "density_matrix")])["results"]
    for a, b in zip(results[0]["observables"], results[1]["observables"]):
        assert a["expectation"] == pytest.approx(b["expectation"], abs=1e-12)


@pytest.mark.parametrize("item", [
    {},
    {"qasm": BELL, "shots": 0},
    {"qasm": BELL, "shots": 10 ** 9},
    {"qasm": BELL, "primitive": "magic"},
    {"qasm": BELL, "execution_mode": "gpu"},
    {"qasm": BELL, "primitive": "estimator"},
    {"qasm": BELL, "primitive": "estimator", "observables": ["ZZZ"]},
    {"qasm": BELL, "primitive": "estimator", "observables": ["ZQ"]},
    {"qasm": ROTATED, "execution_mode": "stabilizer"},
    {"qasm": BELL, "execution_mode": "statevector", "noisy": True},
    {"qasm": to_qasm2(QuantumCircuit(11).h(0)), "noisy": True},
])
def test_items_that_cannot_run_are_refused(item):
    with pytest.raises(ValueError):
        execute_runtime_batch_pubs([item])


def test_batch_size_is_limited():
    for size in (0, 33):
        with pytest.raises(ValueError):
            execute_runtime_batch_pubs([{"qasm": BELL}] * size)
