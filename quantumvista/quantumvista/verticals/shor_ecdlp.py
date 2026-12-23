"""Shor's algorithm for the elliptic-curve discrete logarithm on very small curves, simulated exactly.

Given a curve y^2 = x^3 + a x + b over F_p, a point G of order r and Q = d G, the algorithm finds d. The native
engine (cpp_core/shor_ecdlp.cpp) computes the exact distribution of the measured pair (j1, j2); only the public
point Q goes in, never d.

One measured pair gives d in one of two ways:
  * one rounding: k1 = round(j1 r / 2^m), k2 = round(j2 r / 2^m), d = -k1 / k2 mod r if k2 is invertible mod r;
  * up to nine candidates: for each register take the floor, the rounding and the ceiling of j r / 2^m (3 x 3
    pairs, fewer once duplicates are dropped) and keep the d that satisfies d G = Q.
Both success rates are reported; the second is what one would do in practice, since checking a candidate is cheap.

These curves have at most a few hundred points. The simulation says nothing about the cost of the attack on a
real 256-bit curve.
"""

from __future__ import annotations

import ctypes
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ..native import check as _check
from ..native import load as _native

__all__ = ["CURVE_PRESETS", "curve_points", "point_order", "multiply_point", "run_shor_ecdlp"]

_DP = ctypes.POINTER(ctypes.c_double)
_IP = ctypes.POINTER(ctypes.c_int32)

# y^2 = x^3 + 7 is the equation of Bitcoin's curve secp256k1, here over tiny fields.
CURVE_PRESETS: Dict[str, Dict[str, Any]] = {
    "secp256k1_fp11": {"title": "y^2 = x^3 + 7 over F_11", "p": 11, "a": 0, "b": 7, "g": (7, 8), "m": 4},
    "secp256k1_fp13": {"title": "y^2 = x^3 + 7 over F_13", "p": 13, "a": 0, "b": 7, "g": (11, 5), "m": 4},
    "secp256k1_fp17": {"title": "y^2 = x^3 + 7 over F_17", "p": 17, "a": 0, "b": 7, "g": (15, 13), "m": 5},
    "secp256k1_fp43": {"title": "y^2 = x^3 + 7 over F_43", "p": 43, "a": 0, "b": 7, "g": (2, 12), "m": 6},
    "cyclic_z8_fp7": {"title": "y^2 = x^3 + 4x over F_7", "p": 7, "a": 4, "b": 0, "g": (3, 2), "m": 3},
}


def curve_points(p: int, a: int, b: int) -> List[Tuple[int, int]]:
    """All affine points of the curve (p prime, 5 to 1021)."""
    n = _check(_native().qv_ec_points(p, a, b, None, 0), "qv_ec_points")
    xy = np.zeros(2 * n, dtype=np.int32)
    _check(_native().qv_ec_points(p, a, b, xy.ctypes.data_as(_IP), n), "qv_ec_points")
    return [(int(x), int(y)) for x, y in xy.reshape(n, 2)]


def point_order(p: int, a: int, b: int, point: Tuple[int, int]) -> int:
    """The smallest r > 0 with r P = infinity."""
    return _check(_native().qv_ec_order(p, a, b, *point), "qv_ec_order")


def multiply_point(p: int, a: int, b: int, point: Tuple[int, int], k: int) -> Optional[Tuple[int, int]]:
    """k P, or None for the point at infinity."""
    x, y = ctypes.c_int32(), ctypes.c_int32()
    _check(_native().qv_ec_mul(p, a, b, *point, k, ctypes.byref(x), ctypes.byref(y)), "qv_ec_mul")
    return None if x.value < 0 else (x.value, y.value)


def run_shor_ecdlp(p: int = 13, a: int = 0, b: int = 7, g: Optional[Tuple[int, int]] = (11, 5),
                   secret_d: Optional[int] = 5, register_bits: int = 4, runs: int = 20, seed: int = 2026,
                   public_key: Optional[Tuple[int, int]] = None) -> Dict[str, Any]:
    """Simulate the algorithm on (G, Q) with two registers of `register_bits` (1 to 9) qubits.

    Give either `secret_d` (then Q = d G) or `public_key` Q (then secret_d must be None). Without `g` the first
    point of largest order is used. `probability_map[j1][j2]` is the exact distribution, `recovered_d` the d
    that the most likely readings give. `sampled_runs` draws `runs` readings from the distribution and says
    for each which d the two methods return (None: no candidate passed the check d G = Q).
    """
    p, a, b, m = int(p), int(a), int(b), int(register_bits)
    if g is None:
        g = max(curve_points(p, a, b), key=lambda pt: point_order(p, a, b, pt))
    gx, gy = (int(v) for v in g)
    if not 1 <= m <= 9:
        raise ValueError("register_bits must be 1 to 9")
    if not 0 <= int(runs) <= 1000:
        raise ValueError("runs must be 0 to 1000")
    r = point_order(p, a, b, (gx, gy))
    if (secret_d is None) == (public_key is None):
        raise ValueError("give either secret_d or public_key")
    if public_key is not None:
        d, q = None, (int(public_key[0]), int(public_key[1]))
    else:
        d = int(secret_d)
        if not 1 <= d < r:
            raise ValueError(f"the secret must be 1 to {r - 1}: the point ({gx}, {gy}) has order {r}")
        q = multiply_point(p, a, b, (gx, gy), d)
        assert q is not None  # 0 < d < r
    lib, size = _native(), 1 << m
    t0 = time.perf_counter()
    prob = np.zeros((size, size), dtype=np.float64)
    info = np.zeros(4, dtype=np.int32)
    _check(lib.qv_shor_distribution(p, a, b, gx, gy, *q, m, 0, 0, prob.ctypes.data_as(_DP),
                                    info.ctypes.data_as(_IP)), "qv_shor_distribution")
    single, nine = ctypes.c_double(), ctypes.c_double()
    _check(lib.qv_shor_success(p, a, b, gx, gy, *q, m, r, prob.ctypes.data_as(_DP), ctypes.byref(single),
                               ctypes.byref(nine)), "qv_shor_success")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    def recover(j1: int, j2: int, mode: int) -> Optional[int]:
        out = ctypes.c_int32()
        found = _check(lib.qv_shor_recover(p, a, b, gx, gy, *q, m, r, j1, j2, mode, ctypes.byref(out)), "qv_shor_recover")
        return int(out.value) if found else None

    def reading(flat: int) -> Dict[str, Any]:
        j1, j2 = divmod(int(flat), size)
        return {"j1": j1, "j2": j2, "probability": float(prob[j1, j2]), "d_one_rounding": recover(j1, j2, 0),
                "d_up_to_nine_candidates": recover(j1, j2, 1)}

    flat = prob.reshape(-1)
    top = [reading(k) for k in np.argsort(-flat, kind="stable")[:12]]
    drawn = np.random.default_rng(seed).choice(flat.size, size=int(runs), p=flat / flat.sum())
    points = curve_points(p, a, b)
    return {
        "engine": "native_shor_ecdlp",
        "curve": {"p": p, "a": a, "b": b, "group_order": len(points) + 1, "points": points,
                  "generator": [gx, gy], "order_r": r, "public_key": list(q)},
        "secret_d": d,
        "register_bits": m,
        "total_qubits": int(info[2]),
        "success_probability_one_rounding": float(single.value),
        "success_probability_up_to_nine_candidates": float(nine.value),
        "probability_sum": float(flat.sum()),
        "recovered_d": next((t["d_up_to_nine_candidates"] for t in top if t["d_up_to_nine_candidates"] is not None), None),
        "top_readings": top,
        "sampled_runs": [reading(k) for k in drawn],
        "probability_map": prob.tolist(),
        "elapsed_ms": round(elapsed_ms, 3),
    }
