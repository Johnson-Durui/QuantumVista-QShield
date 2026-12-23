"""Surface code with repeated, faulty syndrome measurement (phenomenological noise).

In every round each data qubit gets an X error with probability `p_data`, and each check outcome is read wrongly
with probability `p_meas`; a last perfect round closes the history. This is the standard phenomenological model.
It is *not* circuit-level noise: no gates, no ancilla errors, no correlated two-qubit errors are modelled.

The decoder matches detection events (changes between consecutive rounds) in space and time with exact
minimum-weight perfect matching; everything runs in the native engine `phenomenological_qec`.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from ..simulators.cpp_engine import run_phenomenological_qec_cpp
from .surface_code import get_surface_code


def run_phenomenological_study(
    distances: Sequence[int] = (3, 5, 7),
    error_rates: Sequence[float] = (0.01, 0.02, 0.03, 0.04),
    rounds: Optional[int] = None,
    trials_per_point: int = 4000,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Logical error rates with p_data = p_meas = p. `rounds` defaults to the distance of each code."""
    if not distances or not error_rates:
        raise ValueError("give at least one distance and one error rate")
    t0 = time.perf_counter()
    curves: List[Dict[str, Any]] = []
    for d in distances:
        code = get_surface_code(int(d))
        logical = np.zeros(code.num_data, dtype=np.uint8)
        logical[list(code.logical_z_qubits)] = 1
        n_rounds = int(d) if rounds is None else int(rounds)
        points = []
        for k, p in enumerate(error_rates):
            r = run_phenomenological_qec_cpp(
                code.hz, logical, rounds=n_rounds, p_data=float(p), p_meas=float(p),
                num_trials=trials_per_point, seed=int(seed) + 1000 * int(d) + k,
            )
            points.append({
                "p": float(p),
                "failures": r["failures"],
                "logical_error_rate": r["logical_error_rate_total"],
                "ci95": r["logical_error_rate_ci95"],
                "logical_error_rate_per_round": r["logical_error_rate_per_round"],
                "avg_detection_events": r["avg_detection_events"],
            })
        curves.append({"distance": int(d), "rounds": n_rounds, "points": points})
    return {
        "engine": "native_phenomenological_qec",
        "noise_model": "phenomenological: data and measurement errors with the same probability, no gate errors",
        "decoder": "exact minimum-weight perfect matching",
        "trials_per_point": int(trials_per_point),
        "curves": curves,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
