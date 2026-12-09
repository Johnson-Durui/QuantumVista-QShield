"""
QuantumVista Cloud Enterprise v5.9 Tests:
  1. 23rd C++20 Engine: 8-Qubit LiH Active-Space Exact Sector FCI vs Particle-Conserving Givens UCCSD PES
  2. XZZX Biased-Noise Surface Code vs Standard CSS under eta=100x Z-Bias
  3. FastAPI In-Process Endpoint Integration (/api/v1/algorithms/advanced modes lih_8q_uccsd_pes & xzzx_biased_qec)
"""

from __future__ import annotations

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.qec import run_xzzx_biased_noise_benchmark
from quantumvista.simulators.cpp_engine import run_lih_8q_uccsd_pes_cpp
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_lih_8q_givens_uccsd_fci_pes_cpp():
    res = run_lih_8q_uccsd_pes_cpp(max_iters=180)
    assert res["chemical_accuracy_verified"] is True
    k = res["kpis"]
    assert 1.4 <= k["equilibrium_r_angstrom"] <= 1.8
    assert k["max_uccsd_error_mha"] < 0.5
    assert k["rhf_breakdown_at_3p2a_mha"] > 90.0
    assert k["max_n_up_conservation_err"] < 1e-13
    assert k["max_n_dn_conservation_err"] < 1e-13
    assert k["max_norm_err"] < 1e-13
    assert len(res["pes_curve"]) == 9


def test_xzzx_biased_noise_surface_code_beats_css():
    res = run_xzzx_biased_noise_benchmark(distance=7, bias_eta=100.0, trials=4000, seed=2026)
    assert res["xzzx_advantage_verified"] is True
    assert res["p0p10_suppression_factor"] > 4.0
    assert res["above_css_threshold_p0p14"]["d7_beats_d5_above_css_threshold"] is True


def test_v59_advanced_endpoints_inprocess(tmp_path):
    app = create_cloud_app(database_url=f"sqlite:///{(tmp_path / 'qv59.db').as_posix()}", start_worker=False)
    client = InProcessCloudClient(app)
    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "lih_8q_uccsd_pes"})
    assert s1 == 200 and b1["chemical_accuracy_verified"] is True

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "xzzx_biased_qec", "params": {"trials": 3000}})
    assert s2 == 200 and b2["xzzx_advantage_verified"] is True
