"""QuantumVista Cloud v5.5 — Quantum Thermal Gibbs/TFD & QBM + CVaR-QAOA Warehouse VRP Tests."""

from __future__ import annotations

from quantumvista.cloud_api import create_cloud_app
from quantumvista.simulators.cpp_engine import run_quantum_gibbs_qbm_cpp
from quantumvista.verticals import solve_quantum_warehouse_vrp_cvar_qaoa
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_quantum_gibbs_tfd_and_boltzmann_machine():
    res = run_quantum_gibbs_qbm_cpp(transverse_gamma_x=0.45, qbm_train_epochs=120, learning_rate=0.25)
    assert res["engine"] == "cpp20_quantum_gibbs_tfd_and_boltzmann_machine"
    assert res["kl_final"] < 0.005
    assert res["tvd_final"] < 0.03
    assert res["kl_reduction_factor"] > 250.0
    assert res["tfd_max_entanglement_bits"] > 5.5
    assert res["peak_specific_heat_cv"] > 1.5
    # Entropy strictly decreases as inverse temperature beta rises (cooling!)
    ents = res["thermal_sweep"]["tfd_entropy_bits"]
    assert ents[0] > ents[-1] + 3.0


def test_cvar_qaoa_warehouse_vrp_global_optimum():
    res = solve_quantum_warehouse_vrp_cvar_qaoa(cvar_alpha=0.20, seed=2026)
    assert res["exact_global_optimum"]["optimal_travel_cost_sec"] == 11.6
    assert res["cvar_qaoa_p2"]["found_exact_global_optimum"] is True
    assert res["cvar_qaoa_p2"]["exact_optimal_prob"] > res["standard_qaoa_p2"]["exact_optimal_prob"]
    assert res["cvar_qaoa_p2"]["exact_optimal_prob"] > 0.15


def test_cloud_v55_api_routes(tmp_path):
    app = create_cloud_app(database_url=f"sqlite:///{tmp_path / 'qv55.db'}", start_worker=False)
    client = InProcessCloudClient(app)

    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "quantum_gibbs_qbm"})
    assert s1 == 200
    assert b1["kl_reduction_factor"] > 250.0

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "quantum_vrp_cvar"})
    assert s2 == 200
    assert b2["cvar_qaoa_p2"]["found_exact_global_optimum"] is True
