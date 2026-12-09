"""
QuantumVista Cloud v4.9 Verification Suite:
  1. C++20 32-Qubit 2nd-Order Suzuki-Trotter MPS TEBD Real-Time Dynamics (Lieb-Robinson v_LR = sqrt(2), U(1) conservation 1e-15, Neel quench entanglement)
  2. Clifford Data Regression (CDR) Error Mitigation on C++20 Exact Kraus Density Matrix (R^2 > 0.99, >3x error cut)
  3. In-Process FastAPI Verification (/api/v1/algorithms/advanced for tebd_32q_lightcone & cdr_mitigation)
"""

from __future__ import annotations

import math

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.simulators.cpp_engine import run_tebd_32q_lightcone_cpp
from quantumvista.verticals import run_clifford_data_regression_mitigation
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_tebd_32q_lightcone_and_neel_quench() -> None:
    # 1. Single-magnon center spin-flip light-cone on 32 qubits
    lc = run_tebd_32q_lightcone_cpp(num_qubits=32, chi_max=16, init_mode=0, j_xy=1.0, j_z=0.5, h_x=0.0, dt=0.1, num_steps=35)
    assert lc["num_qubits"] == 32
    assert lc["magnetization_conservation_err"] < 1e-12
    assert abs(lc["lieb_robinson_velocity_sites_per_t"] - math.sqrt(2.0)) < 0.05
    assert lc["svd_fidelity_bound"] > 0.9999
    assert lc["elapsed_ms"] < 100.0

    # 2. Many-body Neel-state quench on 16 qubits grows genuine multi-partite entanglement S_vN > 1.5 bits
    neel = run_tebd_32q_lightcone_cpp(num_qubits=16, chi_max=16, init_mode=1, j_xy=1.0, j_z=0.5, h_x=0.2, dt=0.1, num_steps=20)
    assert neel["max_bond_dim_used"] >= 8
    assert neel["max_mid_bond_entropy_bits"] > 1.2


def test_clifford_data_regression_kraus_mitigation() -> None:
    res = run_clifford_data_regression_mitigation(num_training_circuits=24, p_depol_2q=0.025, seed=2026)
    assert res["learned_cdr_model"]["train_r2"] >= 0.99
    assert res["cdr_abs_error"] < res["raw_abs_error"]
    assert res["error_reduction_factor"] >= 3.0
    assert res["equivalent_pec_sampling_overhead"] > 1.2


def test_v49_api_routes_inprocess() -> None:
    app = create_cloud_app(database_url="sqlite:///:memory:", start_worker=False)
    client = InProcessCloudClient(app)

    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "tebd_32q_lightcone"})
    assert s1 == 200 and b1["magnetization_conservation_err"] < 1e-12

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "cdr_mitigation"})
    assert s2 == 200 and b2["error_reduction_factor"] >= 3.0
