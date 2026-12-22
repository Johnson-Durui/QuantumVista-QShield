"""Tests for QuantumVista Cloud Enterprise v5.7:
  - 21st C++20 Engine: 12-Majorana Zero-Mode Non-Abelian Topological Braiding Simulator
  - Quantum Pharma Vertical: 2D HP-Lattice Protein Folding CVaR-QAOA Optimizer
  - FastAPI /api/v1/algorithms/advanced integration for both modes.
"""

from __future__ import annotations

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.simulators.cpp_engine import run_majorana_topological_braiding_cpp
from quantumvista.verticals import solve_quantum_protein_folding_qaoa
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_12majorana_nonabelian_braiding_and_yang_baxter() -> None:
    res = run_majorana_topological_braiding_cpp(wire_xi_um=0.25, local_noise_ghz=0.05)
    assert res["non_abelian_braiding_verified"] is True
    k = res["kpis"]
    assert k["clifford_anticomm_max_err"] < 1e-13
    assert k["yang_baxter_frobenius_err"] < 1e-13
    assert abs(k["non_abelian_commutator_norm"] - 1.0) < 1e-6
    assert k["b0_power8_identity_err"] < 1e-13
    assert abs(k["logical_x_braid_fidelity"] - 1.0) < 1e-9
    assert abs(k["logical_hadamard_x_abs"] - 1.0) < 1e-9
    assert abs(k["topo_bell_stabilizer_witness"] - 1.0) < 1e-9
    assert k["global_fermion_parity_err"] < 1e-13
    assert k["topo_protection_gain_at_2p5um"] > 1e6


def test_quantum_hp_protein_folding_cvar_qaoa() -> None:
    res = solve_quantum_protein_folding_qaoa(cvar_alpha=0.25, seed=2026)
    assert res["exact_native_ground_state"]["min_energy"] == -3.5
    assert res["exact_native_ground_state"]["max_hh_contacts"] == 1
    assert res["cvar_qaoa_p2"]["found_exact_native_fold"] is True
    assert res["cvar_qaoa_p2"]["native_fold_prob"] > res["standard_qaoa_p2"]["native_fold_prob"]
    assert res["cvar_amplification_vs_random"] > 2.5


def test_v57_fastapi_routes_inprocess(tmp_path) -> None:
    app = create_cloud_app(database_url=f"sqlite:///{tmp_path / 'qv57.db'}", start_worker=False)
    client = InProcessCloudClient(app)
    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "majorana_braiding"})
    assert s1 == 200 and b1["non_abelian_braiding_verified"] is True

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "protein_folding_qaoa"})
    assert s2 == 200 and b2["cvar_qaoa_p2"]["found_exact_native_fold"] is True
