"""Phase estimation, order finding, Grover search, VQE and QAOA against formulas and brute force."""

import math

import numpy as np
import pytest

from quantumvista.native import NativeError
from quantumvista.simulators.cpp_engine import (
    run_grover_pow_preimage_cpp, run_lanczos_pauli_cpp, run_vqa_vqe_adam_cpp, vqe_energy_and_gradient_cpp,
)
from quantumvista.verticals import run_exact_shor_factorization, run_qpe_eigenphase, solve_weighted_maxcut_qaoa
from quantumvista.verticals.shor_exact import order_finding_distribution

from numpy_reference import PAULI


# ---- phase estimation and factoring -----------------------------------------------------------------


@pytest.mark.parametrize("phase,m", [(0.3125, 5), (1 / 3, 6), (0.7071, 8), (0.9999, 4), (0.0, 3)])
def test_phase_estimation_follows_the_closed_form(phase, m):
    run = run_qpe_eigenphase(phase, m)
    assert run["max_deviation_from_closed_form"] < 1e-12
    assert run["phase_error"] <= 0.5 / 2 ** m + 1e-12


@pytest.mark.parametrize("n,a", [(15, 2), (15, 7), (21, 2), (35, 3), (33, 5)])
def test_order_finding_distribution_equals_a_direct_fourier_sum(n, a):
    m = 8
    dist = order_finding_distribution(n, a, m)
    size = 1 << m
    values = np.array([pow(a, x, n) for x in range(size)])
    want = np.zeros(size)
    for v in np.unique(values):  # the second register is measured (or ignored): add up probabilities
        want += np.abs(np.fft.fft(values == v)) ** 2 / size ** 2
    assert np.max(np.abs(dist - want)) < 1e-12


@pytest.mark.parametrize("n,factors", [(15, [3, 5]), (21, [3, 7]), (35, [5, 7])])
def test_factoring_small_numbers(n, factors):
    run = run_exact_shor_factorization(n)
    assert sorted(run["factors"]) == factors
    a, r = run["base_a"], run["order"]
    assert pow(a, r, n) == 1 and all(pow(a, k, n) != 1 for k in range(1, r))
    assert 0.0 < run["success_probability_one_run"] <= 1.0


@pytest.mark.parametrize("n", [16, 17, 25 * 5, 1, 0])
def test_factoring_refuses_what_the_circuit_cannot_do(n):
    with pytest.raises(ValueError):
        run_exact_shor_factorization(n)


# ---- Grover ----------------------------------------------------------------------------------------


def toy_hash32(v: int, seed: int) -> int:
    """The C++ function `toy_hash32`, written again from its description."""
    m = 0xFFFFFFFF
    h = (v ^ seed) & m
    for shift, mult in ((16, 0x7FEB352D), (15, 0x846CA68B)):
        h ^= h >> shift
        h = h * mult & m
    return (h ^ h >> 16) & m


def test_grover_follows_the_rotation_formula():
    run = run_grover_pow_preimage_cpp(12, 8, 20261209, max_iterations=40)
    marked, size = run["marked_items_M"], run["search_space_N"]
    theta = math.asin(math.sqrt(marked / size))
    for point in run["trajectory"]:
        assert point["success_probability"] == pytest.approx(math.sin((2 * point["iteration"] + 1) * theta) ** 2, abs=1e-12)
    assert (size, marked, run["best_iteration"]) == (4096, 11, 15)
    assert run["success_probability"] == pytest.approx(0.998675, abs=1e-6)
    assert run["norm_error"] < 1e-12


def test_grover_winners_really_have_the_leading_zeros():
    run = run_grover_pow_preimage_cpp(10, 5, 77, max_winners=1024)
    assert len(run["winners"]) == run["marked_items_M"]
    assert all(int(item["hash_hex"], 16) >> 27 == 0 for item in run["winners"])
    assert sum(item["probability"] for item in run["winners"]) == pytest.approx(run["success_probability"], abs=1e-12)


def test_grover_refuses_bad_sizes():
    for bad in ((3, 2), (17, 2), (8, 0), (8, 33)):
        with pytest.raises(NativeError):
            run_grover_pow_preimage_cpp(*bad)


# ---- variational -----------------------------------------------------------------------------------


def dense(n: int, terms) -> np.ndarray:
    total = np.zeros((2 ** n, 2 ** n), dtype=complex)
    for pauli, coeff in terms.items():
        m = np.eye(1)
        for ch in pauli:  # qubit 0 comes first in the string and is the least significant bit
            m = np.kron(PAULI[ch], m)
        total += coeff * m
    return total


def tfim(n: int, j: float, h: float):
    terms = {}
    for q in range(n):
        terms["".join("Z" if k in (q, (q + 1) % n) else "I" for k in range(n))] = -j
        terms["".join("X" if k == q else "I" for k in range(n))] = -h
    return terms


def ansatz_state(n: int, layers: int, params) -> np.ndarray:
    """Layers of RY on every qubit and CZ between neighbours, plus a last layer of RY."""
    psi = np.zeros(2 ** n)
    psi[0] = 1.0
    idx = np.arange(2 ** n)
    params = np.asarray(params).reshape(layers + 1, n)
    sign = np.ones(2 ** n)
    for q in range(n - 1):
        sign[(idx >> q & 1 == 1) & (idx >> q + 1 & 1 == 1)] *= -1
    for layer in range(layers + 1):
        for q in range(n):
            c, s = math.cos(params[layer, q] / 2), math.sin(params[layer, q] / 2)
            low = idx[idx >> q & 1 == 0]
            a, b = psi[low].copy(), psi[low | 1 << q].copy()
            psi[low], psi[low | 1 << q] = c * a - s * b, s * a + c * b
        if layer < layers:
            psi = psi * sign
    return psi


def test_vqe_energy_and_gradient():
    n, layers = 4, 2
    terms = {**tfim(n, 1.0, 0.75), "XYYX": 0.3, "IZXI": -0.2}
    h = dense(n, terms)
    rng = np.random.default_rng(1)
    params = rng.uniform(-2, 2, n * (layers + 1))

    def energy(p):
        psi = ansatz_state(n, layers, p)
        return float(np.real(psi @ h @ psi))

    e, grad = vqe_energy_and_gradient_cpp(n, terms, params, num_layers=layers)
    assert e == pytest.approx(energy(params), abs=1e-12)
    for k in range(len(params)):
        step = np.eye(len(params))[k] * 1e-5
        assert grad[k] == pytest.approx((energy(params + step) - energy(params - step)) / 2e-5, abs=1e-8)


def test_vqe_reaches_the_ground_energy_from_above():
    terms = tfim(8, 1.0, 0.75)
    exact = run_lanczos_pauli_cpp(8, terms)["eigenvalues"][0]
    run = run_vqa_vqe_adam_cpp(8, terms, num_layers=4, max_iters=200)
    assert exact == pytest.approx(np.linalg.eigvalsh(dense(8, terms))[0], abs=1e-10)
    assert exact - 1e-9 <= run["optimized_energy"] < exact + 0.05
    assert run["optimized_energy"] == pytest.approx(min(run["energy_history"] + [run["optimized_energy"]]))


def test_vqe_refuses_bad_input():
    with pytest.raises((NativeError, ValueError)):
        run_vqa_vqe_adam_cpp(15, {"Z" * 15: 1.0})
    with pytest.raises((NativeError, ValueError)):
        run_vqa_vqe_adam_cpp(2, {"ZZ": float("nan")})
    with pytest.raises((NativeError, ValueError)):
        run_vqa_vqe_adam_cpp(2, {"ZQ": 1.0})


def test_qaoa_on_a_ring_of_eight():
    """A depth-1 QAOA cuts exactly 3/4 of the edges of a long even ring, depth p at least (2p+1)/(2p+2) of them."""
    ring = [(q, (q + 1) % 8, 1.0) for q in range(8)]
    run = solve_weighted_maxcut_qaoa(8, ring, depths=(1, 2))
    assert run["exact_max_cut"] == 8.0 and sorted(run["optimal_bitstrings"]) == ["01010101", "10101010"]
    ratios = [r["approximation_ratio"] for r in run["depth_results"]]
    assert ratios[0] == pytest.approx(0.75, abs=1e-4)
    assert ratios[1] == pytest.approx(5 / 6, abs=2e-3)


def test_qaoa_refuses_bad_graphs():
    for args in ((1, [(0, 0, 1.0)]), (4, []), (4, [(0, 4, 1.0)]), (4, [(0, 0, 1.0)]), (4, [(0, 1, -1.0)]), (15, None)):
        with pytest.raises(ValueError):
            solve_weighted_maxcut_qaoa(*args)
