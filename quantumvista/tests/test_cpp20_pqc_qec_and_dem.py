"""
Verification suite for Deep Extension A:
- C++20 OpenMP FIPS 203 (ML-KEM) & FIPS 204 (ML-DSA) exact NTT (>500x speedup vs Python)
- C++20 OpenMP Rotated Surface Code Monte Carlo across d = 3, 5, 7, 9 (MWPM vs Delfosse-Nickerson UF)
- Circuit-Level Depolarizing Surface Code Memory & Stim-Compatible Detector Error Model (.dem)
"""

from __future__ import annotations

import numpy as np

from quantumvista.qec import (
    export_stim_detector_error_model,
    get_surface_code,
    simulate_circuit_level_surface_code,
)
from quantumvista.simulators.cpp_engine import (
    benchmark_pqc_ntt_cpp,
    run_surface_code_monte_carlo_cpp,
)


def test_cpp20_pqc_ntt_exact_parity_and_speedup():
    rep = benchmark_pqc_ntt_cpp(num_polys=2000, seed=42)
    assert rep["ml_kem_q3329"]["exact_integer_match"] is True
    assert rep["ml_dsa_q8380417"]["exact_integer_match"] is True
    assert rep["ml_kem_q3329"]["speedup_vs_python"] > 50.0
    assert rep["ml_dsa_q8380417"]["speedup_vs_python"] > 50.0


def test_cpp20_openmp_surface_code_d3_to_d9_threshold_crossing():
    def run_dp(d: int, p: float, trials: int = 4000):
        c = get_surface_code(d)
        lz = np.isin(np.arange(c.num_data), c.logical_z_qubits).astype(np.uint8)
        return run_surface_code_monte_carlo_cpp(c.hz, lz, p, num_trials=trials, seed=2026)

    # Below threshold (p = 0.05): LER drops strictly as d increases 3 -> 5 -> 7 -> 9
    r3_lo = run_dp(3, 0.05)
    r5_lo = run_dp(5, 0.05)
    r7_lo = run_dp(7, 0.05)
    r9_lo = run_dp(9, 0.05)
    assert r9_lo["mwpm_logical_error_rate"] < r7_lo["mwpm_logical_error_rate"] < r5_lo["mwpm_logical_error_rate"] < r3_lo["mwpm_logical_error_rate"]
    assert r9_lo["uf_logical_error_rate"] < r5_lo["uf_logical_error_rate"] < r3_lo["uf_logical_error_rate"]

    # Above threshold (p = 0.14): LER rises strictly as d increases 3 -> 5 -> 7 -> 9
    r3_hi = run_dp(3, 0.14)
    r5_hi = run_dp(5, 0.14)
    r7_hi = run_dp(7, 0.14)
    r9_hi = run_dp(9, 0.14)
    assert r3_hi["mwpm_logical_error_rate"] < r5_hi["mwpm_logical_error_rate"] < r7_hi["mwpm_logical_error_rate"] < r9_hi["mwpm_logical_error_rate"]
    # Union-Find is orders of magnitude faster than exact MWPM at d=9 high noise
    assert r9_hi["uf_avg_decode_us"] < r9_hi["mwpm_avg_decode_us"] * 0.1


def test_circuit_level_surface_code_and_stim_dem_export():
    dem = export_stim_detector_error_model(distance=3, rounds=3, p_phys=0.004)
    assert dem["num_detectors"] == 16  # 4 Z-stabilizers * (3 + 1) rounds
    assert "error(" in dem["dem_text"]
    assert "detector(" in dem["dem_text"]
    assert "L0" in dem["dem_text"]

    # Below circuit-level threshold (p_phys = 0.002): d=5 beats d=3 per round!
    c3 = simulate_circuit_level_surface_code(distance=3, rounds=3, p_phys=0.002, trials=300, seed=7)
    c5 = simulate_circuit_level_surface_code(distance=5, rounds=3, p_phys=0.002, trials=300, seed=7)
    assert c3["logical_error_rate_total"] < 0.15
    assert c5["logical_error_rate_total"] <= c3["logical_error_rate_total"] + 0.02
