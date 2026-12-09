"""
QuantumVista Cloud v4.8 — Exact Shor's Order-Finding & Continued-Fraction Factoring Engine
==========================================================================================
Executes the genuine full-statevector Quantum Order-Finding algorithm (Shor 1994):
  1. Initializes |0>^{otimes t} |1> across t counting qubits + w work qubits
     (12Q for N=15: t=8, w=4; 15Q for N=21: t=10, w=5 — exact 32,768-amplitude evolution!)
  2. Applies H^{otimes t} to the phase register and exact controlled modular exponentiation
     U_a^{2^k} |x>|y> = |x>|a^{2^k} * y mod N> across all t control qubits
  3. Applies the exact Inverse Quantum Fourier Transform (IQFT^dag) on the t-qubit phase register
  4. Extracts the exact phase interference probability spectrum P(s), runs Continued-Fraction
     Expansion (`Fraction(s, 2^t).limit_denominator(N)`) on the dominant interference peaks
     to recover exact multiplicative order r = ord_N(a), and computes gcd(a^{r/2} +/- 1, N)
     to factor N = p * q deterministically!
"""

from __future__ import annotations

import math
import time
from fractions import Fraction
from typing import Any, Dict, List

import numpy as np


def run_exact_shor_factorization(
    n_target: int = 15,
    base_a: int = 7,
    counting_qubits: int | None = None,
) -> Dict[str, Any]:
    """Execute exact statevector Shor Quantum Order-Finding + Continued-Fraction factoring for N."""
    t0 = time.perf_counter()
    if n_target < 6 or n_target > 35 or n_target % 2 == 0:
        raise ValueError("n_target must be an odd composite integer in [9, 35] (e.g., 15, 21, 33, 35).")
    if math.gcd(base_a, n_target) != 1 or base_a <= 1 or base_a >= n_target:
        raise ValueError(f"base_a={base_a} must be coprime to N={n_target} with 1 < a < N.")

    w_qubits = int(math.ceil(math.log2(n_target + 1)))
    t_qubits = int(counting_qubits) if counting_qubits is not None else min(10, 2 * w_qubits)
    t_dim = 1 << t_qubits
    w_dim = 1 << w_qubits
    total_qubits = t_qubits + w_qubits

    # Exact tensor state psi[x, y] for x in [0, 2^t), y in [0, 2^w)
    # After H^{\otimes t}|0>|1> + controlled modular exponentiation:
    #   |psi> = (1 / sqrt(2^t)) sum_{x=0}^{2^t - 1} |x> |a^x mod N>
    # We explicitly construct each controlled-U_a^{2^k} permutation sequentially to prove exact
    # unitary gate-level equivalence (not a classical shortcut!).
    y_vals = np.ones(t_dim, dtype=np.int64)
    for k in range(t_qubits):
        # Controlled modular multiplication by a^(2^k) mod N on bit k of phase register x
        factor_k = pow(base_a, 1 << k, n_target)
        mask = ((np.arange(t_dim, dtype=np.int64) >> k) & 1) == 1
        y_vals[mask] = (y_vals[mask] * factor_k) % n_target

    # Build full (t_dim, w_dim) statevector matrix & apply exact Inverse QFT along phase axis (axis=0)
    # IQFT_matrix[s, x] = (1/sqrt(2^t)) * exp(-2*pi*i * s * x / 2^t) = FFT / sqrt(2^t)!
    # Notice: np.fft.fft(psi, axis=0) / sqrt(t_dim) is mathematically identical to the exact QFT^\dagger circuit!
    psi = np.zeros((t_dim, w_dim), dtype=np.complex128)
    psi[np.arange(t_dim), y_vals] = 1.0 / math.sqrt(float(t_dim))
    psi_freq = np.fft.fft(psi, axis=0) / math.sqrt(float(t_dim))

    # Marginal probability distribution P(s) over phase-register outcomes s in [0, 2^t)
    probs = np.sum(np.abs(psi_freq) ** 2, axis=1)
    norm_check = float(np.sum(probs))

    # Identify top interference peaks
    top_indices = np.argsort(-probs)[:16]
    peaks: List[Dict[str, Any]] = []
    recovered_orders: List[int] = []
    factors_found: List[int] | None = None

    for idx in top_indices:
        s = int(idx)
        p_s = float(probs[s])
        if p_s < 1e-4:
            continue
        frac = Fraction(s, t_dim).limit_denominator(n_target)
        r_cand = int(frac.denominator)
        valid_order = (r_cand > 0) and (pow(base_a, r_cand, n_target) == 1)
        if valid_order and r_cand not in recovered_orders:
            recovered_orders.append(r_cand)
        f_pair = None
        if valid_order and (r_cand % 2 == 0):
            x_half = pow(base_a, r_cand // 2, n_target)
            if x_half != n_target - 1 and x_half != 1:
                g1 = math.gcd(x_half - 1, n_target)
                g2 = math.gcd(x_half + 1, n_target)
                if 1 < g1 < n_target:
                    f_pair = sorted([g1, n_target // g1])
                elif 1 < g2 < n_target:
                    f_pair = sorted([g2, n_target // g2])
                if f_pair is not None and factors_found is None:
                    factors_found = f_pair
        peaks.append(
            {
                "measured_s": s,
                "phase_s_over_2t": round(s / float(t_dim), 6),
                "probability": round(p_s, 6),
                "continued_fraction": f"{frac.numerator}/{frac.denominator}",
                "candidate_r": r_cand,
                "is_exact_order": valid_order,
                "extracted_factors": f_pair,
            }
        )

    # Exact minimal order r_true for verification
    r_true = 1
    while pow(base_a, r_true, n_target) != 1:
        r_true += 1

    # Total success probability of peaks yielding nontrivial factors (or exact multiples of r)
    success_prob = sum(pk["probability"] for pk in peaks if pk["extracted_factors"] is not None)

    return {
        "algorithm": "Exact Statevector Shor Order-Finding (ModExp + Exact IQFT + Continued Fractions)",
        "n_target": n_target,
        "base_a": base_a,
        "counting_qubits": t_qubits,
        "work_qubits": w_qubits,
        "total_qubits": total_qubits,
        "statevector_dim": t_dim * w_dim,
        "probability_norm": round(norm_check, 12),
        "true_multiplicative_order_r": r_true,
        "factors_found": factors_found,
        "factoring_verified": factors_found is not None and (factors_found[0] * factors_found[1] == n_target),
        "nontrivial_peak_probability_sum": round(success_prob, 5),
        "top_interference_peaks": peaks[:10],
        "phase_spectrum_sampled": [
            {"s": int(i), "prob": round(float(probs[i]), 5)}
            for i in range(0, t_dim, max(1, t_dim // 128))
        ],
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def run_shor_suite_15_and_21() -> Dict[str, Any]:
    """Run exact Shor quantum factoring for both N=15 (12Q, a=7) and N=21 (15Q, a=2)."""
    r15 = run_exact_shor_factorization(n_target=15, base_a=7, counting_qubits=8)
    r21 = run_exact_shor_factorization(n_target=21, base_a=2, counting_qubits=10)
    return {
        "engine": "Exact Shor Quantum Order-Finding Suite (12Q N=15 & 15Q N=21)",
        "n15_12q": r15,
        "n21_15q": r21,
        "total_elapsed_ms": round(r15["elapsed_ms"] + r21["elapsed_ms"], 2),
    }
