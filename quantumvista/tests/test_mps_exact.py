"""MPS engine against the exact state vector: <Z>, Schmidt entropies of every bond, truncation bookkeeping."""

import math

import numpy as np
import pytest

from quantumvista.native import NativeError
from quantumvista.simulators.cpp_engine import run_mps_tensor_network_cpp
from quantumvista.statevector import GateOp, QuantumCircuit

from numpy_reference import run_circuit, schmidt_entropies_bits, z_expectations

ONE_Q = ["h", "x", "y", "z", "s", "sdg", "t", "tdg", "sx", "sxdg", "rx", "ry", "rz", "p"]
PAIRS = ["cx", "cz", "crx", "cry", "crz", "swap", "iswap", "rzz", "rxx", "ryy"]


def random_brickwork(n, layers, seed):
    """The same circuit as MPS ops and as a QuantumCircuit for the reference."""
    rng = np.random.default_rng(seed)
    ops, qc = [], QuantumCircuit(n)
    for layer in range(layers):
        for q in range(n):
            g = ONE_Q[rng.integers(len(ONE_Q))]
            t = float(rng.uniform(-3, 3))
            ops.append((g, q, -1, t))
            qc.ops.append(GateOp(g, (q,), (), (t,) if g in ("rx", "ry", "rz", "p") else ()))
        for q in range(layer % 2, n - 1, 2):
            g = PAIRS[rng.integers(len(PAIRS))]
            t = float(rng.uniform(-3, 3))
            a, b = (q, q + 1) if rng.random() < 0.5 else (q + 1, q)
            ops.append((g, a, b, t))
            if g in ("swap", "iswap", "rzz", "rxx", "ryy"):
                qc.ops.append(GateOp(g, (a, b), (), (t,) if g.startswith("r") else ()))
            else:
                base = {"cx": "x", "cz": "z", "crx": "rx", "cry": "ry", "crz": "rz"}[g]
                qc.ops.append(GateOp(base, (b,), (a,), (t,) if base.startswith("r") else ()))
    return ops, qc


@pytest.mark.parametrize("seed", [11, 12, 13])
def test_no_truncation_reproduces_exact_z_and_schmidt_entropies(seed):
    n = 12
    ops, qc = random_brickwork(n, 6, seed)
    psi = run_circuit(qc)
    r = run_mps_tensor_network_cpp(n, ops, chi_max=64)
    assert np.max(np.abs(np.array(r["z_expectations"]) - z_expectations(psi, n))) < 1e-10
    assert np.max(np.abs(np.array(r["bond_entanglement_entropy_bits"]) - schmidt_entropies_bits(psi, n))) < 1e-9
    assert r["discarded_weight"] < 1e-20
    assert r["truncation_fidelity_bound"] == pytest.approx(1.0, abs=1e-12)


def test_truncation_reports_the_discarded_weight_and_a_true_fidelity_bound():
    # GHZ with chi = 1: the first CX leaves Schmidt values (1/sqrt2, 1/sqrt2); one is dropped (weight 1/2),
    # after which the state is a product state with fidelity exactly 1/2 with the GHZ state.
    n = 6
    ops = [("h", 0, -1, 0.0)] + [("cx", q, q + 1, 0.0) for q in range(n - 1)]
    r = run_mps_tensor_network_cpp(n, ops, chi_max=1)
    assert r["discarded_weight"] == pytest.approx(0.5, abs=1e-12)
    assert r["truncation_fidelity_bound"] == pytest.approx(0.5, abs=1e-12)
    assert all(abs(abs(z) - 1.0) < 1e-12 for z in r["z_expectations"])
    full = run_mps_tensor_network_cpp(n, ops, chi_max=8)
    assert all(abs(s - 1.0) < 1e-12 for s in full["bond_entanglement_entropy_bits"])
    assert full["truncation_fidelity_bound"] == pytest.approx(1.0)


def test_bound_holds_against_the_exact_state_when_truncating():
    n = 10
    ops, qc = random_brickwork(n, 8, 21)
    psi = run_circuit(qc)
    z_exact = z_expectations(psi, n)
    prev = 1.0
    for chi in (16, 8, 4):
        r = run_mps_tensor_network_cpp(n, ops, chi_max=chi)
        assert r["max_bond_dim_used"] <= chi
        assert 0.0 <= r["truncation_fidelity_bound"] <= prev + 1e-12
        prev = r["truncation_fidelity_bound"]
        # |<Z>_trunc - <Z>_exact| <= 2 * trace distance <= 2 sqrt(1 - F) for pure states
        err = np.max(np.abs(np.array(r["z_expectations"]) - z_exact))
        assert err <= 2 * math.sqrt(max(0.0, 1 - r["truncation_fidelity_bound"])) + 1e-9


def test_refuses_unknown_gates_far_pairs_and_bad_indices():
    with pytest.raises(ValueError):
        run_mps_tensor_network_cpp(4, [("cx", 0, 2, 0.0)])
    with pytest.raises(ValueError):
        run_mps_tensor_network_cpp(4, [("ccx", 0, 1, 0.0)])
    with pytest.raises(NativeError):
        run_mps_tensor_network_cpp(4, [("h", 900, -1, 0.0)])
    with pytest.raises(NativeError):
        run_mps_tensor_network_cpp(4, [("cx", 3, 4, 0.0)])
