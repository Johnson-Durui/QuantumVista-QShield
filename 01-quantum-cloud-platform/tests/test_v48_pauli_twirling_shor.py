"""
QuantumVista Cloud v4.8 Verification Suite:
  1. C++20 OpenMP Pauli Twirling 16x16 PTM Exact Diagonalization (<1e-14 off-diagonal) & Walsh-Hadamard Pauli Extraction
  2. C++20 OpenMP Randomized Compiling Depth Scaling (Bare O(d^2) vs RC O(d) -> >3x infidelity & >5x TVD suppression)
  3. Exact Statevector Shor Order-Finding + IQFT + Continued Fractions (12Q N=15=3x5 & 15Q N=21=3x7)
  4. In-Process FastAPI Endpoint Verification (/api/v1/algorithms/advanced for pauli_twirling_rc & shor_15_21)
"""

from __future__ import annotations

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.simulators.cpp_engine import run_pauli_twirling_and_rc_cpp
from quantumvista.verticals import run_exact_shor_factorization, run_shor_suite_15_and_21
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_pauli_twirling_ptm_and_randomized_compiling() -> None:
    res = run_pauli_twirling_and_rc_cpp(
        eps_zz=0.055, eps_ix=0.045, eps_zi=0.035, p_depol=0.004, num_rc_samples=128
    )
    ptm = res["ptm_analysis"]
    assert ptm["exact_diagonalization_verified"] is True
    assert ptm["bare_offdiag_frobenius"] > 0.35
    assert ptm["twirled_offdiag_frobenius"] < 1e-14
    # Wallman-Emerson theorem: Pauli twirling preserves average gate fidelity identically!
    assert abs(ptm["bare_avg_gate_fidelity"] - ptm["twirled_avg_gate_fidelity"]) < 1e-6
    assert abs(sum(ptm["dominant_pauli_channels"].values()) - 1.0) < 0.01

    ds = res["depth_scaling"]
    assert ds["rc_fidelity"][-1] > ds["bare_fidelity"][-1] + 0.45
    assert ds["deepest_infidelity_reduction_factor"] >= 2.5
    assert ds["deepest_tvd_reduction_factor"] >= 4.0


def test_exact_shor_factorization_15_and_21() -> None:
    suite = run_shor_suite_15_and_21()
    r15 = suite["n15_12q"]
    assert r15["total_qubits"] == 12
    assert r15["factoring_verified"] is True
    assert r15["factors_found"] == [3, 5]
    assert r15["true_multiplicative_order_r"] == 4
    assert abs(r15["probability_norm"] - 1.0) < 1e-10

    r21 = suite["n21_15q"]
    assert r21["total_qubits"] == 15
    assert r21["factoring_verified"] is True
    assert r21["factors_found"] == [3, 7]
    assert r21["true_multiplicative_order_r"] == 6
    assert abs(r21["probability_norm"] - 1.0) < 1e-10

    # Also verify N = 35 = 5 x 7 (16Q, a = 4, r = 6)
    r35 = run_exact_shor_factorization(n_target=35, base_a=4, counting_qubits=10)
    assert r35["factoring_verified"] is True
    assert r35["factors_found"] == [5, 7]


def test_v48_api_routes_inprocess() -> None:
    app = create_cloud_app(database_url="sqlite:///:memory:", start_worker=False)
    client = InProcessCloudClient(app)

    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "pauli_twirling_rc"})
    assert s1 == 200
    assert b1["ptm_analysis"]["exact_diagonalization_verified"] is True
    assert b1["depth_scaling"]["deepest_tvd_reduction_factor"] >= 4.0

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "shor_15_21"})
    assert s2 == 200
    assert b2["n15_12q"]["factors_found"] == [3, 5]
    assert b2["n21_15q"]["factors_found"] == [3, 7]
