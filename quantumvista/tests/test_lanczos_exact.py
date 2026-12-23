"""Lanczos engine against dense diagonalisation, and its residuals and convergence flags."""

import numpy as np
import pytest

from quantumvista.native import NativeError
from quantumvista.simulators.cpp_engine import run_lanczos_pauli_cpp
from quantumvista.verticals.spin_models import heisenberg_chain, ising_2d, lowest_levels

from numpy_reference import pauli_hamiltonian_matrix, z_expectations


def random_hamiltonian(n, terms, seed):
    rng = np.random.default_rng(seed)
    return {"".join(rng.choice(list("IXYZ"), n)): float(rng.normal()) for _ in range(terms)}


@pytest.mark.parametrize("seed", range(6))
def test_random_pauli_sums_match_dense_diagonalisation(seed):
    n = 9
    ham = random_hamiltonian(n, 40, seed)
    exact = np.linalg.eigvalsh(pauli_hamiltonian_matrix(ham))
    r = run_lanczos_pauli_cpp(n, ham)
    assert r["converged"] == [True] * 4
    assert np.max(np.abs(np.array(r["eigenvalues"]) - exact[:4])) < 1e-9


@pytest.mark.parametrize("ham,n", [(heisenberg_chain(8), 8), (ising_2d(3, 3, 1.0, 2.0), 9)])
def test_spin_models_with_degenerate_levels(ham, n):
    vals, vecs = np.linalg.eigh(pauli_hamiltonian_matrix(ham))
    r = run_lanczos_pauli_cpp(n, ham)
    assert all(r["converged"])
    distinct = vals[np.r_[True, np.diff(vals) > 1e-9]]
    assert np.max(np.abs(np.array(r["eigenvalues"]) - distinct[: len(r["eigenvalues"])])) < 1e-9
    assert vals[1] - vals[0] > 1e-6      # the ground state itself is unique in both cases
    assert np.max(np.abs(np.array(r["ground_z"]) - z_expectations(vecs[:, 0], n))) < 1e-7


def test_an_unfinished_run_says_so_and_its_residual_is_an_honest_error_bar():
    n = 9
    ham = random_hamiltonian(n, 40, 1)
    exact = np.linalg.eigvalsh(pauli_hamiltonian_matrix(ham))
    r = run_lanczos_pauli_cpp(n, ham, max_krylov_dim=12, max_matvecs=12)
    assert not r["ground_energy_converged"]
    for e, res in zip(r["eigenvalues"], r["residual_norms"]):
        assert res > 1e-6
        assert np.min(np.abs(exact - e)) <= res * (1 + 1e-9)
    assert r["ground_energy"] >= exact[0] - 1e-12


def test_restarts_reach_the_same_answer_as_a_long_basis():
    ham = heisenberg_chain(10)
    a = run_lanczos_pauli_cpp(10, ham, max_krylov_dim=16)
    b = run_lanczos_pauli_cpp(10, ham, max_krylov_dim=200)
    assert all(a["converged"]) and all(b["converged"])
    assert np.max(np.abs(np.array(a["eigenvalues"]) - np.array(b["eigenvalues"]))) < 1e-9


def test_an_operator_with_two_distinct_eigenvalues_returns_two():
    r = run_lanczos_pauli_cpp(4, {"ZIII": 1.5})
    assert r["eigenvalues"] == pytest.approx([-1.5, 1.5])
    assert r["converged"] == [True, True]


def test_two_by_two_torus_counts_each_bond_twice():
    # On a 2 x 2 torus the right and left neighbour are the same site, so the bond coupling doubles.
    exact = np.linalg.eigvalsh(pauli_hamiltonian_matrix(ising_2d(2, 2, 1.0, 1.0)))
    assert lowest_levels("ising_2d", lx=2, ly=2, g=1.0)["ground_energy"] == pytest.approx(exact[0], abs=1e-9)


def test_refusals():
    with pytest.raises(ValueError):
        run_lanczos_pauli_cpp(4, {"XXI": 1.0})
    with pytest.raises(ValueError):
        run_lanczos_pauli_cpp(4, {"XXQI": 1.0})
    with pytest.raises(ValueError):
        run_lanczos_pauli_cpp(17, {"X" * 17: 1.0})
    with pytest.raises(NativeError):
        run_lanczos_pauli_cpp(4, {"XXII": float("nan")})
    with pytest.raises(NativeError):
        run_lanczos_pauli_cpp(4, {"XXII": 1.0}, max_krylov_dim=5000, max_matvecs=5000)
