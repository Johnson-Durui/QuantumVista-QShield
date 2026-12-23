"""Spin-chain dynamics (TEBD on a matrix product state) against the full state vector."""

import numpy as np
import pytest

from quantumvista.native import NativeError
from quantumvista.simulators.cpp_engine import run_tebd_spin_chain_cpp

from numpy_reference import X, Y, Z


def on_pair(op: np.ndarray, psi: np.ndarray, q: int) -> np.ndarray:
    """Apply a 4x4 matrix to sites q, q+1; the first site is the most significant bit of the matrix index."""
    return np.moveaxis(np.tensordot(op.reshape(2, 2, 2, 2), psi, axes=([2, 3], [q, q + 1])), [0, 1], [q, q + 1])


def bond_hamiltonian(q: int, n: int, jxy: float, jz: float, hx: float) -> np.ndarray:
    h = jxy * (np.kron(X, X) + np.kron(Y, Y)) / 2 + jz * np.kron(Z, Z)
    left, right = (1.0 if q == 0 else 0.5), (1.0 if q == n - 2 else 0.5)
    return h + hx * (left * np.kron(X, np.eye(2)) + right * np.kron(np.eye(2), X))


def expm(h: np.ndarray, dt: float) -> np.ndarray:
    e, v = np.linalg.eigh(h)
    return (v * np.exp(-1j * dt * e)) @ v.conj().T


def magnetisation(psi: np.ndarray, n: int) -> np.ndarray:
    p = np.abs(psi) ** 2
    return np.array([np.sum(np.take(p, 0, axis=q)) - np.sum(np.take(p, 1, axis=q)) for q in range(n)])


ONE_FLIP, NEEL = 0, 1


def start_state(n: int, mode: int) -> np.ndarray:
    psi = np.zeros((2,) * n, dtype=complex)
    psi[tuple(q % 2 if mode == NEEL else int(q == n // 2) for q in range(n))] = 1.0
    return psi


def exact(n, mode, jxy, jz, hx, t):
    psi = start_state(n, mode)
    full = np.zeros((2 ** n, 2 ** n), dtype=complex)
    eye = np.eye(2 ** n, dtype=complex).reshape((2,) * n + (2 ** n,))
    for q in range(n - 1):
        full += on_pair(bond_hamiltonian(q, n, jxy, jz, hx), eye, q).reshape(2 ** n, 2 ** n)
    return (expm(full, t) @ psi.reshape(-1)).reshape((2,) * n)


CASES = [(ONE_FLIP, 1.0, 0.0, 0.0), (NEEL, 1.0, 0.7, 0.0), (NEEL, 0.8, -0.5, 0.6)]


@pytest.mark.parametrize("mode,jxy,jz,hx", CASES)
def test_chain_matches_the_exact_evolution_and_converges_with_the_step(mode, jxy, jz, hx):
    n, t = 8, 0.8
    want = magnetisation(exact(n, mode, jxy, jz, hx, t), n)
    errors = []
    for steps in (16, 32):
        run = run_tebd_spin_chain_cpp(n, chi_max=16, init_mode=mode, j_xy=jxy, j_z=jz, h_x=hx,
                                      dt=t / steps, num_steps=steps)
        assert run["discarded_weight"] < 1e-20
        errors.append(np.max(np.abs(np.asarray(run["z_grid"])[-1] - want)))
    assert errors[1] < 2e-3
    assert 3.3 < errors[0] / errors[1] < 4.8  # second-order splitting: half the step, a quarter of the error


def test_middle_bond_entropy_is_the_one_of_the_state():
    n, t, steps = 8, 0.6, 240
    run = run_tebd_spin_chain_cpp(n, chi_max=16, init_mode=NEEL, j_xy=1.0, j_z=0.3, h_x=0.0, dt=t / steps,
                                  num_steps=steps)
    s = np.linalg.svd(exact(n, NEEL, 1.0, 0.3, 0.0, t).reshape(16, 16), compute_uv=False) ** 2
    s = s[s > 1e-15]
    assert run["mid_bond_entropy_bits"][-1] == pytest.approx(-np.sum(s * np.log2(s)), abs=1e-4)


def test_spin_flips_spread_ballistically_and_magnetisation_is_kept():
    run = run_tebd_spin_chain_cpp(40, chi_max=16, init_mode=ONE_FLIP, j_xy=1.0, j_z=0.0, h_x=0.0, dt=0.02,
                                  num_steps=100)
    assert abs(run["total_magnetization_drift"]) < 1e-10
    # A free particle with E(k) = 2 J cos k spreads as sqrt(<v^2>) t = sqrt(2) J t.
    assert run["rms_spread_speed"] == pytest.approx(np.sqrt(2.0), rel=1e-3)


def test_bad_input_is_refused():
    for bad in ({"num_qubits": 3}, {"num_steps": 0}):
        with pytest.raises(ValueError):
            run_tebd_spin_chain_cpp(**{"num_qubits": 8, **bad})
    for bad in ({"chi_max": 1}, {"dt": 0.0}, {"j_z": float("nan")}, {"init_mode": 2}):
        with pytest.raises(NativeError):
            run_tebd_spin_chain_cpp(**{"num_qubits": 8, **bad})
