"""
QuantumVista Cloud Enterprise v6.0 Tests (Engines #24 & #25 -> 25/25 Native C++20):
  1. 24th C++20 Engine: Analog Soft-IQ Log-Likelihood-Ratio (LLR) Exact 32-State Viterbi MAP Spacetime QEC Decoder
  2. 25th C++20 Engine: 12-Qubit (4,096-Dim) 1+2-Body Counterdiabatic (CD/STA) Frustrated Spin-Glass Annealing
  3. FastAPI In-Process Endpoint Integration (/api/v1/algorithms/advanced modes soft_iq_llr_qec & counterdiabatic_anneal_12q)
"""

from __future__ import annotations

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.simulators.cpp_engine import (
    run_quantum_annealing_cd_12q_cpp,
    run_soft_iq_llr_qec_decoder_cpp,
)
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_analog_soft_iq_llr_spacetime_qec_decoder_cpp():
    res = run_soft_iq_llr_qec_decoder_cpp(p_data_per_round=0.015, trials_per_point=12000, seed=2026)
    assert res["soft_iq_advantage_verified"] is True
    k = res["kpis"]
    assert k["snr_1p8_ler_soft"] < k["snr_1p8_ler_hard"]
    assert k["snr_1p8_suppression_factor"] > 1.5
    assert k["peak_suppression_factor"] > 1.8
    assert res["shots_per_sec"] > 200_000
    assert len(res["sweep"]) == 7
    for row in res["sweep"]:
        assert row["ler_soft_iq"] <= row["ler_hard"]


def test_12q_counterdiabatic_spin_glass_annealing_cpp():
    res = run_quantum_annealing_cd_12q_cpp()
    assert res["cd_speedup_verified"] is True
    assert res["num_qubits"] == 12
    assert res["hilbert_dim"] == 4096
    k = res["kpis"]
    assert k["t1p0_ground_prob_cd"] > 0.45
    assert k["t1p0_ground_prob_adiabatic"] < 0.005
    assert k["t1p0_cd_probability_gain"] > 100.0
    assert k["max_cd_ground_prob"] > 0.50
    assert k["max_unitary_norm_err"] < 1e-12
    assert len(res["ramp_sweep"]) == 7
    for row in res["ramp_sweep"]:
        assert row["prob_counterdiabatic"] > row["prob_adiabatic"]
        assert row["approx_ratio_cd"] > row["approx_ratio_ad"]


def test_v60_advanced_endpoints_inprocess(tmp_path):
    app = create_cloud_app(database_url=f"sqlite:///{(tmp_path / 'qv60.db').as_posix()}", start_worker=False)
    client = InProcessCloudClient(app)
    s1, b1 = client.request(
        "POST",
        "/api/v1/algorithms/advanced",
        json_body={"mode": "soft_iq_llr_qec", "params": {"trials_per_point": 8000}},
    )
    assert s1 == 200 and b1["soft_iq_advantage_verified"] is True

    s2, b2 = client.request(
        "POST",
        "/api/v1/algorithms/advanced",
        json_body={"mode": "counterdiabatic_anneal_12q"},
    )
    assert s2 == 200 and b2["cd_speedup_verified"] is True
