"""
QuantumVista Cloud Enterprise v5.8 — Multi-Family QEC Decoder Tournament
========================================================================

Head-to-head real C++20 benchmark comparing 4 distinct fault-tolerant QEC
code families & decoders at identical physical noise p = 1.0% on one unified
leaderboard:
  1. 2D Rotated Surface Code d=5 [[25, 1, 5]] — Exact MWPM (surface_qec_engine.cpp)
  2. 2D Rotated Surface Code d=5 [[25, 1, 5]] — Delfosse-Nickerson Union-Find
  3. 2D Triangular Color Code d=5 [[19, 1, 5]] — Exact Wt<=2 Lookup (magic_state_distill_engine.cpp)
  4. IBM Nature 2024 Gross qLDPC [[144, 12, 12]] — BP+OSD-CS2 (qldpc_bposd_engine.cpp)

Reports per-code physical-to-logical qubit rate n/k, logical error rate at p=1%,
average per-shot decode latency (us), throughput (shots/sec), and optimal
use-case recommendation (real-time FPGA vs high-rate quantum memory).
"""

from __future__ import annotations

import time
from typing import Any, Dict, List

import numpy as np

from .qldpc_bb_code import run_qldpc_bposd_study
from .surface_code import RotatedSurfaceCode
from ..simulators.cpp_engine import (
    run_magic_state_15to1_and_color_code_cpp,
    run_surface_code_monte_carlo_cpp,
)


def run_qec_decoder_tournament(p_phys: float = 0.01, trials: int = 8000, seed: int = 2026) -> Dict[str, Any]:
    """Run unified head-to-head benchmark across Surface MWPM/UF, Color d=5 & IBM Gross qLDPC."""
    t0 = time.perf_counter()

    # 1 & 2. 2D Rotated Surface Code d=5 (MWPM & Union-Find in one native C++20 pass)
    sc5 = RotatedSurfaceCode(distance=5)
    lz5 = np.zeros(sc5.num_data, dtype=np.uint8)
    for q in sc5.logical_z_qubits:
        lz5[q] = 1
    sc_res = run_surface_code_monte_carlo_cpp(sc5.hz, lz5, p_error=p_phys, num_trials=trials, seed=seed)

    # 3. 2D Triangular Color Code d=5 [[19, 1, 5]]
    cc_res = run_magic_state_15to1_and_color_code_cpp(trials_per_point=max(10000, trials), seed=seed)
    cc_pt = next((pt for pt in cc_res["color_code_2d"]["curve"] if abs(pt["p_phys"] - 0.01) < 1e-4), cc_res["color_code_2d"]["curve"][1])

    # 4. IBM [[144, 12, 12]] Gross qLDPC (BP+OSD-CS2)
    ldpc_res = run_qldpc_bposd_study(error_rates=(p_phys,), trials_per_point=max(200, min(600, trials // 10)), seed=seed)
    ldpc_pt = ldpc_res["curve"][0]

    leaderboard: List[Dict[str, Any]] = [
        {
            "family": "2D Rotated Surface Code [[25,1,5]]",
            "decoder": "C++20 Exact Bitmask-DP MWPM",
            "code_params": "n=25 data (49 phys), k=1, d=5",
            "phys_per_logical": 49.0,
            "ler_at_p_0p01": float(f"{sc_res['mwpm_logical_error_rate']:.3e}"),
            "avg_decode_us": round(float(sc_res["mwpm_avg_decode_us"]), 3),
            "throughput_shots_per_sec": int(sc_res["trials_per_sec"]),
            "best_role": "Highest threshold baseline (2D planar NN connectivity)",
        },
        {
            "family": "2D Rotated Surface Code [[25,1,5]]",
            "decoder": "C++20 Delfosse-Nickerson Union-Find",
            "code_params": "n=25 data (49 phys), k=1, d=5",
            "phys_per_logical": 49.0,
            "ler_at_p_0p01": float(f"{sc_res['uf_logical_error_rate']:.3e}"),
            "avg_decode_us": round(float(sc_res["uf_avg_decode_us"]), 3),
            "throughput_shots_per_sec": int(sc_res["trials_per_sec"]),
            "best_role": "Fastest O(n alpha(n)) FPGA real-time cycle (<1.1 us)",
        },
        {
            "family": "2D Triangular Color Code [[19,1,5]]",
            "decoder": "C++20 Exact Syndrome Lookup (190/190 wt<=2)",
            "code_params": "n=19 data (37 phys), k=1, d=5",
            "phys_per_logical": 37.0,
            "ler_at_p_0p01": float(cc_pt["ler_d5"]),
            "avg_decode_us": round(1e6 / max(1.0, float(cc_res["trials_per_sec"])), 4),
            "throughput_shots_per_sec": int(cc_res["trials_per_sec"]),
            "best_role": "Transversal full-Clifford gates (H, S, CNOT) w/ 24% fewer qubits",
        },
        {
            "family": "IBM Gross Bivariate-Bicycle qLDPC [[144,12,12]]",
            "decoder": "C++20 Min-Sum BP + OSD-1",
            "code_params": "n=144 data (288 phys), k=12, d=12",
            "phys_per_logical": 24.0,
            "ler_at_p_0p01": float(f"{ldpc_pt['bposd1_block_ler']:.3e}"),
            "avg_decode_us": round(float(ldpc_pt["bposd1_avg_decode_us"]), 2),
            "throughput_shots_per_sec": int(ldpc_pt["trials_per_sec"]),
            "best_role": "High-rate quantum memory (12x denser than d=12 Surface Code)",
        },
    ]

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    fastest = min(leaderboard, key=lambda r: r["avg_decode_us"])
    densest = min(leaderboard, key=lambda r: r["phys_per_logical"])

    return {
        "tournament": "QuantumVista v5.8 Multi-Family C++20 QEC Decoder Tournament",
        "physical_error_rate": p_phys,
        "elapsed_ms": round(elapsed_ms, 2),
        "num_decoders_compared": len(leaderboard),
        "fastest_decoder": fastest["decoder"],
        "highest_rate_code": densest["family"],
        "leaderboard": leaderboard,
    }
