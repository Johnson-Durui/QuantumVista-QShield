"""QuantumVista Cloud v5.4 — 12Q Floquet Discrete Time Crystal & Litinski Lattice Surgery Tests."""

from __future__ import annotations

from quantumvista.cloud_api import create_cloud_app
from quantumvista.qec import run_lattice_surgery_benchmark_suite
from quantumvista.simulators.cpp_engine import run_floquet_dtc_12q_cpp
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_12q_floquet_mbl_discrete_time_crystal():
    res = run_floquet_dtc_12q_cpp(num_qubits=12, num_cycles=50, eps_perturb=0.08, disorder_realizations=6)
    assert res["engine"] == "cpp20_openmp_12q_floquet_mbl_discrete_time_crystal"
    assert res["num_qubits"] == 12
    assert res["hilbert_dim"] == 4096
    assert res["dtc_phase_verified"] is True
    # MBL DTC locks period-doubled subharmonic response despite 8% pulse under-rotation!
    assert res["dtc_late_subharmonic_order"] > 0.70
    assert res["dtc_fft_peak_at_half_freq"] > 0.70
    assert res["subharmonic_spectral_lock_ratio"] > 5.0


def test_litinski_surface_code_lattice_surgery_compiler():
    res = run_lattice_surgery_benchmark_suite()
    assert res["clifford_gates_eliminated_zero_cost"] == 18
    assert res["pauli_product_rotations_count"] == 14
    assert res["clifford_commutation_speedup_factor"] >= 1.8
    assert res["recommended_distance_d"] in (11, 15, 19)
    assert len(res["final_ppms"]) == 4
    # Higher distance exponentially suppresses logical failure rate
    sweep = res["distance_sweep"]
    assert sweep[-1]["logical_fail_prob"] < sweep[0]["logical_fail_prob"] * 1e-6


def test_cloud_v54_api_routes(tmp_path):
    app = create_cloud_app(database_url=f"sqlite:///{tmp_path / 'qv54.db'}", start_worker=False)
    client = InProcessCloudClient(app)

    s1, b1 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "floquet_dtc_12q"})
    assert s1 == 200
    assert b1["dtc_phase_verified"] is True

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "lattice_surgery_ftqc"})
    assert s2 == 200
    assert b2["pauli_product_rotations_count"] == 14
