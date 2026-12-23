"""Bivariate bicycle codes (Bravyi, Cross, Gambetta, Maslov, Rall and Yoder, Nature 627, 778, 2024).

CSS codes built from two polynomials A and B over F2[x, y] / (x^l - 1, y^m - 1):

  [[72, 12, 6]]     l = 6,  m = 6
  [[144, 12, 12]]   l = 12, m = 6, the "gross" code
  A = x^3 + y + y^2,  B = y^3 + x + x^2 for both

The constructor checks that X and Z checks commute and computes the number of logical qubits
k = n - rank(H_X) - rank(H_Z) and a basis of logical Z operators by elimination over GF(2). The distance is
quoted from the paper, not computed. Decoding (belief propagation with ordered-statistics post-processing)
runs in the native engine `qldpc_bposd_engine`.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from ..simulators.cpp_engine import run_qldpc_bposd_cpp


@dataclass(frozen=True)
class BBCodeSpec:
    name: str
    ell: int
    m: int
    a_terms: Tuple[Tuple[int, int], ...]  # (power of x, power of y)
    b_terms: Tuple[Tuple[int, int], ...]
    published_distance: int


BB_CODE_SPECS: Dict[str, BBCodeSpec] = {
    "bb_72_12_6": BBCodeSpec(
        name="[[72, 12, 6]] bivariate bicycle code",
        ell=6,
        m=6,
        a_terms=((3, 0), (0, 1), (0, 2)),
        b_terms=((0, 3), (1, 0), (2, 0)),
        published_distance=6,
    ),
    "bb_144_12_12_gross": BBCodeSpec(
        name="[[144, 12, 12]] bivariate bicycle code (gross code)",
        ell=12,
        m=6,
        a_terms=((3, 0), (0, 1), (0, 2)),
        b_terms=((0, 3), (1, 0), (2, 0)),
        published_distance=12,
    ),
}


def _cyclic_shift(size: int, power: int) -> np.ndarray:
    mat = np.zeros((size, size), dtype=np.uint8)
    p = power % size
    for i in range(size):
        mat[i, (i + p) % size] = 1
    return mat


def _gf2_rref(mat: np.ndarray) -> Tuple[np.ndarray, List[int]]:
    """Reduced row echelon form over GF(2) without zero rows, and its pivot columns."""
    a = (np.asarray(mat, dtype=np.uint8) & 1).copy()
    rows, cols = a.shape
    pivots: List[int] = []
    r = 0
    for c in range(cols):
        if r >= rows:
            break
        piv = -1
        for i in range(r, rows):
            if a[i, c] == 1:
                piv = i
                break
        if piv == -1:
            continue
        if piv != r:
            a[[r, piv]] = a[[piv, r]]
        # Eliminate all other rows in column c
        mask = a[:, c] == 1
        mask[r] = False
        a[mask] ^= a[r]
        pivots.append(c)
        r += 1
    return a[: len(pivots)], pivots


def _gf2_nullspace(mat: np.ndarray) -> np.ndarray:
    """Basis of the kernel over GF(2), one vector per row."""
    rref, pivots = _gf2_rref(mat)
    cols = mat.shape[1]
    piv_set = set(pivots)
    free_cols = [c for c in range(cols) if c not in piv_set]
    basis = np.zeros((len(free_cols), cols), dtype=np.uint8)
    for b_idx, fc in enumerate(free_cols):
        basis[b_idx, fc] = 1
        for r_idx, pc in enumerate(pivots):
            if rref[r_idx, fc] == 1:
                basis[b_idx, pc] = 1
    return basis


def _gf2_quotient_basis(subspace_rows: np.ndarray, full_basis: np.ndarray) -> np.ndarray:
    """The vectors of full_basis that are independent modulo the row space of subspace_rows."""
    rref_sub, piv_sub = _gf2_rref(subspace_rows)
    cur_rows = list(rref_sub)
    cur_pivs = list(piv_sub)
    quotient: List[np.ndarray] = []

    for vec in full_basis:
        v = vec.copy()
        for row, pc in zip(cur_rows, cur_pivs):
            if v[pc] == 1:
                v ^= row
        nz = np.flatnonzero(v)
        if len(nz) > 0:
            quotient.append(vec.copy())
            # Add reduced vector to current basis to maintain independence
            new_pc = int(nz[0])
            cur_rows.append(v)
            cur_pivs.append(new_pc)

    return np.asarray(quotient, dtype=np.uint8)


class BivariateBicycleCode:
    """Check matrices H_X, H_Z and logical Z operators of one of the codes above."""

    def __init__(self, spec_id: str = "bb_144_12_12_gross") -> None:
        if spec_id not in BB_CODE_SPECS:
            raise ValueError(f"unknown code {spec_id!r}; choose one of {', '.join(BB_CODE_SPECS)}")
        self.spec_id = spec_id
        self.spec = BB_CODE_SPECS[spec_id]
        ell, m = self.spec.ell, self.spec.m
        lm = ell * m
        self.num_data = 2 * lm
        self.num_checks_each = lm
        self.total_physical_qubits = 4 * lm  # 2*lm data + lm X-checks + lm Z-checks

        def _monomial(xp: int, yp: int) -> np.ndarray:
            return np.kron(_cyclic_shift(ell, xp), _cyclic_shift(m, yp)).astype(np.uint8)

        mat_a = np.zeros((lm, lm), dtype=np.uint8)
        for xp, yp in self.spec.a_terms:
            mat_a ^= _monomial(xp, yp)

        mat_b = np.zeros((lm, lm), dtype=np.uint8)
        for xp, yp in self.spec.b_terms:
            mat_b ^= _monomial(xp, yp)

        self.hx = np.hstack([mat_a, mat_b]).astype(np.uint8)
        self.hz = np.hstack([mat_b.T, mat_a.T]).astype(np.uint8)

        # X and Z checks must commute.
        comm = (self.hx.astype(np.int32) @ self.hz.T.astype(np.int32)) % 2
        if int(np.sum(comm)) != 0:
            raise RuntimeError("X and Z checks do not commute")

        _, piv_x = _gf2_rref(self.hx)
        _, piv_z = _gf2_rref(self.hz)
        self.rank_hx = len(piv_x)
        self.rank_hz = len(piv_z)
        self.num_logical = self.num_data - self.rank_hx - self.rank_hz

        # Logical Z operators commute with every X check and are not products of Z checks.
        ker_hx = _gf2_nullspace(self.hx)
        self.logical_z = _gf2_quotient_basis(self.hz, ker_hx)
        assert self.logical_z.shape[0] == self.num_logical

        self.check_weight = int(np.sum(self.hz[0]))
        self.qubit_degree = int(np.sum(self.hz[:, 0])) + int(np.sum(self.hx[:, 0]))

    def summary(self) -> Dict[str, Any]:
        return {
            "spec_id": self.spec_id,
            "name": self.spec.name,
            "n_data_qubits": self.num_data,
            "k_logical_qubits": self.num_logical,
            "published_distance": self.spec.published_distance,
            "total_physical_qubits": self.total_physical_qubits,
            "encoding_rate_k_over_n": self.num_logical / self.num_data,
            "check_weight": self.check_weight,
            "checks_per_qubit": self.qubit_degree,
            "rank_hx": self.rank_hx,
            "rank_hz": self.rank_hz,
        }


_BB_CACHE: Dict[str, BivariateBicycleCode] = {}


def get_bb_qldpc_code(spec_id: str = "bb_144_12_12_gross") -> BivariateBicycleCode:
    if spec_id not in _BB_CACHE:
        _BB_CACHE[spec_id] = BivariateBicycleCode(spec_id)
    return _BB_CACHE[spec_id]


def run_qldpc_bposd_study(
    spec_id: str = "bb_144_12_12_gross",
    error_rates: Sequence[float] = (0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.08),
    trials_per_point: int = 1000,
    max_bp_iters: int = 40,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Block error rate of belief propagation alone and with ordered-statistics decoding, on the same errors.

    Code-capacity noise: independent X errors, perfect syndrome measurement. A trial fails if any of the k
    logical qubits is wrong.
    """
    if not error_rates:
        raise ValueError("give at least one error rate")
    t0 = time.perf_counter()
    code = get_bb_qldpc_code(spec_id)
    curve: List[Dict[str, Any]] = []
    for idx, p in enumerate(error_rates):
        with_osd, bp_only = (
            run_qldpc_bposd_cpp(
                code.hz, code.logical_z, p_error=float(p), max_bp_iters=max_bp_iters, enable_osd=osd,
                num_trials=trials_per_point, seed=int(seed) + idx * 17,
            )
            for osd in (True, False)
        )
        curve.append({
            "p": float(p),
            "bp_only_block_error_rate": bp_only["logical_block_error_rate"],
            "bp_only_ci95": bp_only["logical_block_error_rate_ci95"],
            "bposd_block_error_rate": with_osd["logical_block_error_rate"],
            "bposd_ci95": with_osd["logical_block_error_rate_ci95"],
            "bp_convergence_rate": with_osd["bp_convergence_rate"],
        })
    return {
        "engine": "native_qldpc_bp_osd",
        "noise_model": "code capacity: independent X errors, perfect syndrome measurement",
        "code": code.summary(),
        "trials_per_point": int(trials_per_point),
        "curve": curve,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
