"""QuantumVista Cloud v5.1 — Bosonic GKP/Kerr-Cat 2D Wigner Engine & 400 km Quantum Repeater Tests."""

from __future__ import annotations

from quantumvista.cloud_api import create_cloud_app
from quantumvista.security import (
    bbpssw_purify_werner,
    dejmps_purify_bell_diagonal,
    run_quantum_repeater_network_simulation,
)
from quantumvista.simulators.cpp_engine import run_bosonic_gkp_cat_wigner_cpp
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_bosonic_gkp_and_kerr_cat_wigner_negativity():
    gkp = run_bosonic_gkp_cat_wigner_cpp(state_mode="gkp_zero", param_val=0.32, grid_n=45, qp_limit=5.5)
    assert gkp["engine"] == "cpp20_openmp_bosonic_gkp_cat_wigner_48fock"
    assert abs(gkp["wigner_integral_norm"] - 1.0) < 0.04
    assert gkp["wigner_min"] < -0.10
    assert gkp["wigner_max"] <= 1.0 / 3.14159 + 0.01
    assert gkp["wigner_negativity_volume"] > 0.5
    assert gkp["non_classical_negativity_verified"] is True
    assert gkp["gkp_squeezing_db"] > 9.0
    # GKP squeezing strictly lowers logical displacement error from 5 dB to 13 dB
    errs = [row["logical_displacement_err"] for row in gkp["gkp_squeezing_sweep"]]
    assert errs[-1] < errs[0] * 0.25

    cat = run_bosonic_gkp_cat_wigner_cpp(state_mode="kerr_cat_4", param_val=2.0, grid_n=45, qp_limit=5.5)
    assert abs(cat["wigner_integral_norm"] - 1.0) < 0.01
    assert cat["wigner_min"] < -0.10
    assert cat["wigner_negativity_volume"] > 0.8
    # Exact 4-component cat lives strictly on photon numbers n % 4 == 0!
    for n_idx, pn in enumerate(cat["fock_probs_0_to_23"]):
        if n_idx % 4 != 0:
            assert pn == 0.0
    # At low photon loss gamma = 0.005, parity-tracked 4-Cat beats unencoded Fock qubit by > 40x!
    assert cat["kerr_cat_loss_sweep"][0]["bosonic_gain_factor"] > 40.0


def test_quantum_repeater_400km_and_dejmps_purification():
    # Direct unit test of DEJMPS quadratic superiority over BBPSSW
    f_b = 0.72
    v_d = (0.72, 0.28 / 3.0, 0.28 / 3.0, 0.28 / 3.0)
    for _ in range(4):
        f_b, _ = bbpssw_purify_werner(f_b)
        v_d, _ = dejmps_purify_bell_diagonal(*v_d)
    assert v_d[0] > 0.96
    assert v_d[0] > f_b + 0.08

    rep = run_quantum_repeater_network_simulation(max_distance_km=400.0)
    assert rep["purification_demo"]["dejmps_beats_bbpssw"] is True
    assert rep["purification_demo"]["final_dejmps_fidelity_4r"] > 0.96
    s400 = rep["summary_at_400km"]
    assert s400["repeater_vs_direct_rate_advantage"] > 500.0
    assert s400["repeater_8hop_end_to_end_fidelity"] > 0.80
    assert s400["repeater_8hop_secret_key_rate_hz"] > 5.0


def test_cloud_v51_api_routes(tmp_path):
    app = create_cloud_app(database_url=f"sqlite:///{tmp_path / 'qv51.db'}", start_worker=False)
    client = InProcessCloudClient(app)

    s1, b1 = client.request(
        "POST", "/api/v1/algorithms/advanced",
        json_body={"mode": "bosonic_gkp_cat", "params": {"state_mode": "kerr_cat_4", "param_val": 2.0}},
    )
    assert s1 == 200
    assert b1["non_classical_negativity_verified"] is True

    s2, b2 = client.request(
        "POST", "/api/v1/algorithms/advanced",
        json_body={"mode": "quantum_repeater_400km", "params": {"max_distance_km": 400.0}},
    )
    assert s2 == 200
    assert b2["summary_at_400km"]["repeater_vs_direct_rate_advantage"] > 500.0
