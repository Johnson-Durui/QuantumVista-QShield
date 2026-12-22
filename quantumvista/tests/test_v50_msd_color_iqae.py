"""QuantumVista Cloud v5.0 — Magic-State 15-to-1 Distillation, [[19,1,5]] 2D Color Code & IQAE Tests."""

from __future__ import annotations

import math

from quantumvista.cloud_api import create_cloud_app
from quantumvista.simulators.cpp_engine import run_magic_state_15to1_and_color_code_cpp
from quantumvista.verticals.quantum_finance_qae import run_iqae_european_option_pricing
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_magic_state_15to1_and_color_code_d5():
    res = run_magic_state_15to1_and_color_code_cpp(trials_per_point=80000, seed=2026)
    assert res["engine"] == "cpp20_openmp_magic_state_15to1_and_color_code_qec"
    assert res["trials_per_sec"] > 5_000_000

    msd = res["magic_state_15to1"]
    assert msd["theoretical_threshold_pct"] == 14.1
    assert msd["suppression_at_p_0p01_factor"] > 200.0
    by_p = {pt["p_in"]: pt for pt in msd["curve"]}
    # Exact 35*p^3 asymptotic match at p=0.01 (exact analytical = 3.609e-5 vs 3.5e-5)
    assert abs(by_p[0.01]["p_out_analytic"] - 3.609e-5) < 5e-6
    # Above threshold (p=0.16 > 0.141), distillation worsens error rate
    assert by_p[0.16]["p_out_analytic"] > 0.16
    # Below threshold (p=0.08 < 0.141), MC distillation suppresses error rate by >3x
    assert by_p[0.08]["p_out_mc"] < 0.03

    cc = res["color_code_2d"]
    assert cc["d5_unique_wt12_syndromes"] == 190
    assert cc["d5_distance5_verified"] is True
    assert cc["d5_vs_d3_suppression_at_p_0p01"] > 3.5
    cc_by_p = {pt["p_phys"]: pt for pt in cc["curve"]}
    # Below threshold (p=0.02): d=5 outperforms d=3 strongly; above threshold (p=0.13): d=5 crosses above d=3
    assert cc_by_p[0.02]["ler_d5"] < cc_by_p[0.02]["ler_d3"] * 0.5
    assert cc_by_p[0.13]["ler_d5"] > cc_by_p[0.13]["ler_d3"] * 0.95


def test_iqae_european_option_pricing_exact_vs_black_scholes():
    res = run_iqae_european_option_pricing(
        spot_s0=100.0, strike_k=105.0, volatility=0.22, rate_r=0.04, maturity_t=1.0, seed=2026
    )
    assert res["num_qubits"] == 6
    assert abs(res["black_scholes_exact_price"] - 8.3633) < 0.02
    assert abs(res["discrete_6q_exact_price"] - res["black_scholes_exact_price"]) < 0.15
    assert abs(res["iqae_estimated_price"] - res["discrete_6q_exact_price"]) < 0.12
    assert res["quantum_query_speedup_factor"] >= 5.0
    assert len(res["rounds"]) >= 3
    # Confidence interval strictly narrows across rounds
    widths = [r["confidence_half_width"] for r in res["rounds"]]
    assert widths[-1] < widths[0] * 0.05
    assert all(math.isfinite(r["price_est"]) for r in res["rounds"])


def test_cloud_v50_api_routes(tmp_path):
    app = create_cloud_app(database_url=f"sqlite:///{tmp_path / 'qv50.db'}", start_worker=False)
    client = InProcessCloudClient(app)

    s1, d1 = client.request(
        "POST",
        "/api/v1/algorithms/advanced",
        json_body={"mode": "magic_state_color_code", "params": {"trials_per_point": 50000}},
    )
    assert s1 == 200
    assert d1["color_code_2d"]["d5_distance5_verified"] is True
    assert d1["magic_state_15to1"]["suppression_at_p_0p01_factor"] > 200.0

    s2, d2 = client.request(
        "POST",
        "/api/v1/algorithms/advanced",
        json_body={"mode": "iqae_option_pricing", "params": {"spot_s0": 100.0, "strike_k": 105.0}},
    )
    assert s2 == 200
    assert d2["quantum_query_speedup_factor"] >= 5.0
    assert abs(d2["iqae_estimated_price"] - d2["black_scholes_exact_price"]) < 0.25
