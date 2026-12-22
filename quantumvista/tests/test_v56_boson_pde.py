"""Tests for QuantumVista Cloud Enterprise v5.6:
  - 20th C++20 Engine: Photonic Boson Sampling & Exact Gray-Code Glynn Permanent (up to 18x18)
  - Quantum Scientific Computing: 6-Qubit Gate-Level QFT Spectral PDE + Carleman Nonlinear Burgers Fluid
  - FastAPI /api/v1/algorithms/advanced integration for both modes.
"""

from __future__ import annotations

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.simulators.cpp_engine import run_photonic_boson_sampling_cpp
from quantumvista.verticals.quantum_pde_fluid import solve_quantum_qft_spectral_pde_benchmark
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_photonic_boson_sampling_permanent_and_bunching() -> None:
    res = run_photonic_boson_sampling_cpp(max_perm_n=18, seed=2026)
    assert res["permanent_verified"] is True
    assert res["boson_prob_sum_err"] < 1e-12
    assert res["classical_prob_sum_err"] < 1e-12
    # Exact 2-photon 50:50 Hong-Ou-Mandel destructive interference
    assert res["hom_2photon_coincidence_boson"] < 1e-14
    assert abs(res["hom_2photon_coincidence_class"] - 0.5) < 1e-12
    # Exact Glynn vs Ryser independent cross-verification at n=10
    assert res["glynn_vs_ryser_n10_rel_err"] < 1e-12
    # Multi-photon bosonic bunching & interference separation from distinguishable particles
    assert res["bunching_enhancement_ratio"] > 1.05
    assert res["tvd_boson_vs_classical"] > 0.20
    assert len(res["permanent_scaling"]) == 6
    assert res["permanent_scaling"][-1]["n"] == 18


def test_quantum_qft_spectral_pde_and_burgers_carleman() -> None:
    res = solve_quantum_qft_spectral_pde_benchmark(num_qubits=6, evolution_time=0.25)
    qft = res["qft_spectral_pde"]
    assert qft["exact_unitary_spectral_verified"] is True
    assert qft["quantum_state_fidelity"] > 0.99999999999
    assert qft["quantum_l2_error"] < 1e-12
    assert qft["classical_fd2_l2_error"] > qft["quantum_l2_error"] * 1e6
    assert qft["total_circuit_gates"] > 200

    burg = res["burgers_carleman_fluid"]
    conv = burg["carleman_convergence"]
    assert len(conv) == 3
    # Strict geometric convergence K=1 -> K=2 -> K=3 against exact Cole-Hopf
    assert conv[0]["rel_l2_error_vs_cole_hopf"] > conv[1]["rel_l2_error_vs_cole_hopf"]
    assert conv[1]["rel_l2_error_vs_cole_hopf"] > conv[2]["rel_l2_error_vs_cole_hopf"]
    assert burg["k1_to_k3_error_reduction_factor"] > 15.0


def test_v56_fastapi_routes_inprocess(tmp_path) -> None:
    app = create_cloud_app(database_url=f"sqlite:///{tmp_path / 'qv56.db'}", start_worker=False)
    client = InProcessCloudClient(app)
    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "boson_sampling_ryser", "params": {"max_perm_n": 16}})
    assert s1 == 200
    assert b1["permanent_verified"] is True

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "quantum_pde_fluid", "params": {"num_qubits": 6}})
    assert s2 == 200
    assert b2["qft_spectral_pde"]["exact_unitary_spectral_verified"] is True
