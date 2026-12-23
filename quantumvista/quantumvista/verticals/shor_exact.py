"""Shor's order finding for small N, on an exact state vector.

The state after modular exponentiation, sum_x |x>|a^x mod N> / sqrt(2^t), is
written down directly; the inverse quantum Fourier transform of the counting
register is an FFT. So the outcome probabilities are exact, but no gate-level
circuit is built and none is costed. Everything after the measurement (continued
fractions, checking the order, the gcd) is the usual classical post-processing.
"""

from __future__ import annotations

import math
import time
from fractions import Fraction
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

__all__ = ["order_finding_distribution", "factors_from_outcome", "run_exact_shor_factorization"]


def order_finding_distribution(n_target: int, base_a: int, counting_qubits: int) -> np.ndarray:
    """P(s) for the counting register after the inverse Fourier transform."""
    t_dim = 1 << counting_qubits
    w_dim = 1 << n_target.bit_length()
    y = np.ones(t_dim, dtype=np.int64)
    x = np.arange(t_dim, dtype=np.int64)
    for k in range(counting_qubits):  # multiply by a^(2^k) where bit k of x is set
        y = np.where((x >> k) & 1, (y * pow(base_a, 1 << k, n_target)) % n_target, y)
    psi = np.zeros((t_dim, w_dim), dtype=np.complex128)
    psi[x, y] = 1.0 / math.sqrt(t_dim)
    return np.sum(np.abs(np.fft.fft(psi, axis=0) / math.sqrt(t_dim)) ** 2, axis=1)


def factors_from_outcome(s: int, n_target: int, base_a: int, counting_qubits: int) -> Tuple[int, Optional[List[int]]]:
    """(candidate order, factors or None) that one measured value s gives by continued fractions."""
    r = Fraction(s, 1 << counting_qubits).limit_denominator(n_target - 1).denominator
    if pow(base_a, r, n_target) != 1 or r % 2:
        return r, None
    half = pow(base_a, r // 2, n_target)
    for g in (math.gcd(half - 1, n_target), math.gcd(half + 1, n_target)):
        if 1 < g < n_target:
            return r, sorted([g, n_target // g])
    return r, None


def run_exact_shor_factorization(n_target: int = 15, base_a: Optional[int] = None,
                                 counting_qubits: Optional[int] = None) -> Dict[str, Any]:
    """Factor an odd composite N <= 63 with base a (1 < a < N, coprime to N; default: the smallest such a).

    Some bases give no factors (`factors` is None then); the real algorithm would pick another one at random.
    """
    t0 = time.perf_counter()
    n = int(n_target)
    if n < 9 or n > 63 or n % 2 == 0 or all(n % d for d in range(3, math.isqrt(n) + 1, 2)):
        raise ValueError("n_target must be an odd composite number from 9 to 63 (for example 15, 21, 33 or 35)")
    a = next(k for k in range(2, n) if math.gcd(k, n) == 1) if base_a is None else int(base_a)
    if not 1 < a < n or math.gcd(a, n) != 1:
        raise ValueError(f"base_a must satisfy 1 < a < {n} and share no factor with {n}")
    t = 2 * n.bit_length() if counting_qubits is None else int(counting_qubits)
    if not 3 <= t <= 12:
        raise ValueError("counting_qubits must be 3 to 12")

    probs = order_finding_distribution(n, a, t)
    success = 0.0
    factors: Optional[List[int]] = None
    outcomes: Dict[int, Tuple[int, Optional[List[int]]]] = {}
    for s in range(1 << t):
        outcomes[s] = factors_from_outcome(s, n, a, t)
        if outcomes[s][1] is not None:
            success += float(probs[s])
            factors = factors or outcomes[s][1]
    order = 1
    while pow(a, order, n) != 1:
        order += 1
    top = [int(s) for s in np.argsort(-probs, kind="stable")[:16]]
    return {
        "algorithm": "Shor order finding, exact state vector",
        "n_target": n,
        "base_a": a,
        "counting_qubits": t,
        "work_qubits": n.bit_length(),
        "total_qubits": t + n.bit_length(),
        "order": order,
        "factors": factors,
        # Probability that one run (one measured s, no repetition) already gives the factors.
        "success_probability_one_run": success,
        "probability_sum": float(probs.sum()),
        "top_outcomes": [{"s": s, "probability": float(probs[s]), "candidate_order": outcomes[s][0],
                          "factors": outcomes[s][1]} for s in top],
        "distribution": probs.tolist(),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 3),
    }
