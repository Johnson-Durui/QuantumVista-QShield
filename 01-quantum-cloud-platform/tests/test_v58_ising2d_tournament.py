"""
QuantumVista Cloud Enterprise v5.8 Tests:
  1. 22nd C++20 Engine: 2D 4x4 (16-Qubit, 65,536-Dim) Torus TFIM Quantum Phase Transition
     Matrix-Free OpenMP Lanczos + Exact 2x2 Plaquette von Neumann Entanglement Entropy
  2. Multi-Family C++20 QEC Decoder Tournament (Surface MWPM vs UF vs [[19,1,5]] Color vs IBM Gross qLDPC)
  3. FastAPI In-Process Endpoint Integration (/api/v1/algorithms/advanced modes ising_2d_4x4_qpt & qec_decoder_tournament)
"""

from __future__ import annotations

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.qec import run_qec_decoder_tournament
from quantumvista.simulators.cpp_engine import run_2d_ising_4x4_phase_transition_cpp
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_2d_4x4_16q_ising_qpt_lanczos_cpp():
    res = run_2d_ising_4x4_phase_transition_cpp(max_krylov=28)
    assert res["phase_transition_verified"] is True
    assert res["kpis"]["max_eigenpair_residual"] < 1e-6
    assert res["kpis"]["ferro_mz2_at_g1"] > 0.90
    assert res["kpis"]["para_mz2_at_g5"] < 0.15
    assert res["kpis"]["order_suppression_ratio"] > 6.0
    assert res["kpis"]["peak_plaquette_entropy_bits"] > 1.0
    assert 2.2 <= res["kpis"]["critical_field_est_g"] <= 3.4
    assert len(res["sweep"]) == 9
    # Monotonic transverse magnetization increase with field g
    mxs = [pt["mx_transverse"] for pt in res["sweep"]]
    assert all(mxs[i] < mxs[i + 1] for i in range(len(mxs) - 1))
    # Monotonic ferromagnetic order drop with field g
    mzs = [pt["mz2_order"] for pt in res["sweep"]]
    assert all(mzs[i] > mzs[i + 1] for i in range(len(mzs) - 1))


def test_qec_decoder_tournament_four_families():
    res = run_qec_decoder_tournament(p_phys=0.01, trials=4000, seed=2026)
    assert res["num_decoders_compared"] == 4
    assert len(res["leaderboard"]) == 4
    assert "qLDPC" in res["highest_rate_code"]
    for row in res["leaderboard"]:
        assert row["phys_per_logical"] >= 24.0
        assert 0.0 <= row["ler_at_p_0p01"] < 0.05
        assert row["avg_decode_us"] > 0.0
        assert row["throughput_shots_per_sec"] > 1000


def test_v58_advanced_algorithm_endpoints(tmp_path):
    app = create_cloud_app(database_url=f"sqlite:///{(tmp_path / 'qv_v58.db').as_posix()}", start_worker=False)
    client = InProcessCloudClient(app)
    st1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "ising_2d_4x4_qpt", "params": {"max_krylov": 28}})
    assert st1 == 200
    assert b1["phase_transition_verified"] is True
    assert b1["kpis"]["order_suppression_ratio"] > 6.0

    st2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "qec_decoder_tournament", "params": {"p_phys": 0.01, "trials": 3000}})
    assert st2 == 200
    assert b2["num_decoders_compared"] == 4
    assert len(b2["leaderboard"]) == 4
