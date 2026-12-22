"""
QuantumVista Cloud v4.7 Verification Suite:
  1. FTQC Magic-State Factory & IBM Gross qLDPC Resource Estimator (FeMoco, Fermi-Hubbard, RSA-2048, AES-256)
  2. Quantum Imaginary-Time Evolution (QITE) Barren-Plateau-Free Ground-State Cooling (>99% fidelity)
  3. 1D Hadamard Quantum Walk (Ballistic vs Diffusive) & 2D Grover Spatial Search (>15x amplification)
  4. In-Process FastAPI Verification (/api/v1/algorithms/advanced for ftqc_factory & qite_quantum_walks)
"""

from __future__ import annotations

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.qec import estimate_ftqc_resources, run_ftqc_portfolio_comparison
from quantumvista.verticals import run_qite_ground_state_cooling, run_quantum_walk_and_spatial_search
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_ftqc_magic_state_factory_and_qldpc_estimator() -> None:
    comp = run_ftqc_portfolio_comparison(physical_error_rate=0.001, hardware_profile="superconducting_heron_class")
    assert len(comp["workloads"]) == 4
    assert comp["avg_qldpc_qubit_savings_factor"] >= 4.0

    by_id = {w["workload"]["id"]: w for w in comp["workloads"]}
    rsa = by_id["rsa_2048_shor"]
    assert 5_000_000 <= rsa["surface_code_2d"]["total_physical_qubits"] <= 35_000_000
    assert rsa["qldpc_gross_hybrid"]["total_physical_qubits"] < rsa["surface_code_2d"]["total_physical_qubits"]
    assert rsa["qldpc_physical_qubit_savings_factor"] >= 2.5

    femoco = by_id["femoco_chemistry_108q"]
    assert femoco["qldpc_physical_qubit_savings_factor"] >= 5.0

    # Lower physical error rate strictly reduces required surface-code physical qubits
    low_p = estimate_ftqc_resources("rsa_2048_shor", physical_error_rate=0.0001)
    hi_p = estimate_ftqc_resources("rsa_2048_shor", physical_error_rate=0.002)
    assert low_p["surface_code_2d"]["total_physical_qubits"] < hi_p["surface_code_2d"]["total_physical_qubits"]


def test_qite_barren_plateau_free_ground_state_cooling() -> None:
    res = run_qite_ground_state_cooling(num_qubits=4, j_zz=1.0, h_x=0.85, beta_max=3.0, num_steps=30, domain_size=3)
    assert res["final_qite_energy"] < res["initial_energy"] - 0.7
    assert res["relative_energy_error_pct"] < 1.0
    assert res["final_ground_state_fidelity"] >= 0.99
    # Energy should cool monotonically overall
    assert res["qite_energy_curve"][-1] < res["qite_energy_curve"][5] < res["qite_energy_curve"][0]


def test_quantum_walk_ballistic_and_2d_spatial_search() -> None:
    res = run_quantum_walk_and_spatial_search(walk_1d_steps=40, torus_side=8)
    w1 = res["walk_1d"]
    assert w1["ballistic_vs_diffusive_ratio"] >= 3.0
    assert abs(sum(w1["quantum_prob_profile"]) - 1.0) < 1e-4
    assert abs(sum(w1["classical_prob_profile"]) - 1.0) < 1e-4

    w2 = res["spatial_search_2d"]
    assert w2["num_vertices"] == 64
    assert w2["peak_marked_prob"] >= 0.25
    assert w2["amplification_vs_uniform"] >= 15.0


def test_v47_api_routes_inprocess() -> None:
    app = create_cloud_app(database_url="sqlite:///:memory:", start_worker=False)
    client = InProcessCloudClient(app)

    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "ftqc_factory"})
    assert s1 == 200
    assert b1["avg_qldpc_qubit_savings_factor"] >= 4.0

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "qite_quantum_walks"})
    assert s2 == 200
    assert b2["qite"]["final_ground_state_fidelity"] >= 0.99
    assert b2["quantum_walks"]["spatial_search_2d"]["amplification_vs_uniform"] >= 15.0
