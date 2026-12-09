"""
QuantumVista Cloud v4.9.5 Verification Suite:
  1. C++20 OpenMP Matrix-Free Sparse Pauli Lanczos FCI (14Q 16,384-dim + exact 8Q dense eigh validation < 1e-9)
  2. Huang-Kueng-Preskill Classical Shadows Tomography (6Q Cluster State, 33 simultaneous observables, O(1/sqrt(N)) decay)
  3. In-Process FastAPI Verification (/api/v1/algorithms/advanced for lanczos_14q_fci & classical_shadows)
"""

from __future__ import annotations

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.simulators.cpp_engine import benchmark_lanczos_14q_and_8q_validation
from quantumvista.verticals import run_classical_shadows_benchmark
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_lanczos_14q_fci_and_8q_exact_validation() -> None:
    res = benchmark_lanczos_14q_and_8q_validation()
    val = res["exact_8q_validation"]
    assert val["verified_machine_exact"] is True
    assert val["abs_error_e0"] < 1e-8
    assert val["residual_norm"] < 1e-11

    l14 = res["lanczos_14q"]
    assert l14["num_qubits"] == 14
    assert l14["hilbert_dim"] == 16384
    assert l14["eigenpair_residual_norm"] < 1e-4
    assert l14["spectral_gap_e1_minus_e0"] > 0.05
    assert l14["matrix_free_ram_mb"] < 30.0
    assert l14["elapsed_ms"] < 600.0


def test_classical_shadows_cluster_state_tomography() -> None:
    res = run_classical_shadows_benchmark(num_qubits=6, shadow_sizes=(600, 2400, 7200), seed=2026)
    assert res["num_simultaneous_observables"] >= 30
    assert res["final_rmse"] < 0.08
    assert 0.85 <= res["stabilizer_witness_fidelity_est"] <= 1.15
    assert res["sample_complexity_savings_factor"] >= 8.0
    # Monotonic RMSE reduction as shadow budget increases
    rmses = [row["rmse"] for row in res["scaling_curve"]]
    assert rmses[0] > rmses[1] > rmses[2]


def test_v495_api_routes_inprocess() -> None:
    app = create_cloud_app(database_url="sqlite:///:memory:", start_worker=False)
    client = InProcessCloudClient(app)

    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "lanczos_14q_fci"})
    assert s1 == 200 and b1["exact_8q_validation"]["verified_machine_exact"] is True

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "classical_shadows"})
    assert s2 == 200 and b2["final_rmse"] < 0.08
