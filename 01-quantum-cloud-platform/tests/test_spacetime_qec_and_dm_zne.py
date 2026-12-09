"""
QuantumVista Cloud v4.3 — C++20 3D Spacetime/Circuit-Level QEC & Exact Density-Matrix ZNE Verification
======================================================================================================
"""

from __future__ import annotations

import numpy as np

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.qec import RotatedSurfaceCode, run_circuit_level_threshold_sweep
from quantumvista.simulators.cpp_engine import (
    run_circuit_level_qec_cpp,
    run_spacetime_qec_cpp,
    run_statevector_cpp,
)
from quantumvista.statevector import QuantumCircuit
from quantumvista.verticals import fold_circuit_globally, run_density_matrix_unitary_zne, train_data_reuploading_vqc
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_cpp20_3d_phenomenological_spacetime_threshold_suppression() -> None:
    # Below threshold p=0.015 (3 rounds): d=5 must suppress logical error strictly below d=3!
    lers = {}
    for d in (3, 5, 7):
        code = RotatedSurfaceCode(distance=d)
        lz = np.zeros(code.num_data, dtype=np.uint8)
        for q in code.logical_z_qubits:
            lz[q] = 1
        r = run_spacetime_qec_cpp(code.hz, lz, rounds=3, p_data=0.015, p_meas=0.015, num_trials=4000, seed=2026 + d)
        lers[d] = r["logical_error_rate_per_round"]
        assert r["trials_per_sec"] > 50000

    assert lers[5] < lers[3] * 0.5, f"Expected strong 3D phenomenological suppression d5 < d3/2: {lers}"
    assert lers[7] < lers[5], f"Expected d7 < d5 below 3D threshold: {lers}"


def test_cpp20_3d_circuit_level_depolarizing_threshold_crossing() -> None:
    sweep = run_circuit_level_threshold_sweep(distances=(3, 5, 7), rounds=3, trials_per_point=3000, seed=2026)
    assert sweep["engine"] == "cpp20_openmp_circuit_level_mwpm"
    assert sweep["total_trials"] == 3 * 9 * 3000

    # At p_phys = 0.004 (below threshold): d7 < d5 < d3
    c3_004 = next(pt["ler_per_round"] for pt in sweep["curves"]["d3"] if pt["p_phys"] == 0.004)
    c5_004 = next(pt["ler_per_round"] for pt in sweep["curves"]["d5"] if pt["p_phys"] == 0.004)
    c7_004 = next(pt["ler_per_round"] for pt in sweep["curves"]["d7"] if pt["p_phys"] == 0.004)
    assert c7_004 < c5_004 < c3_004

    # Above threshold (p_phys = 0.022): larger distance crosses above smaller distance
    assert sweep["empirical_threshold_d5_d7"] is not None
    assert 0.006 <= sweep["empirical_threshold_d5_d7"] <= 0.022


def test_exact_kraus_density_matrix_unitary_gate_folding_zne() -> None:
    # 1. Verify global unitary folding is exact identity in noiseless limit
    qc = QuantumCircuit(4, name="fold_id")
    qc.ry(0.7, 0).cx(0, 1).rz(0.4, 1).cx(1, 2).s(2).cx(2, 3)
    ref = run_statevector_cpp(qc, shots=0)
    ref_psi = ref["re"] + 1j * ref["im"]
    for lam in (1, 3, 5):
        f_res = run_statevector_cpp(fold_circuit_globally(qc, lam), shots=0)
        f_psi = f_res["re"] + 1j * f_res["im"]
        assert abs(np.vdot(ref_psi, f_psi)) ** 2 > 1.0 - 1e-12

    # 2. Verify real C++20 6-qubit Kraus density-matrix ZNE reduces error by > 10x
    zne = run_density_matrix_unitary_zne(num_qubits=6, p_depol_1q=0.001, p_depol_2q=0.012)
    assert zne["matrix_dim"] == 64
    assert zne["zne_extrapolations"]["richardson_abs_error"] < zne["raw_abs_error"] * 0.1
    assert zne["zne_extrapolations"]["best_error_reduction_factor"] > 10.0
    # Purity & fidelity strictly decrease with noise scale factor lambda
    purs = [p["purity"] for p in zne["folded_points"]]
    assert purs[0] > purs[1] > purs[2] > purs[3]


def test_v43_inprocess_api_routes_for_3d_qec_qml_dm_zne(tmp_path) -> None:
    app = create_cloud_app(database_url=f"sqlite:///{(tmp_path / 'qv43.db').as_posix()}")
    client = InProcessCloudClient(app)

    s1, b1 = client.request("POST", "/api/v1/qec/circuit-level-sweep", json_body={"distances": [3, 5], "trials_per_point": 150})
    assert s1 == 200
    assert "d3" in b1["curves"] and "d5" in b1["curves"]
    assert "error(" in b1["stim_dem_preview"]["dem_text"]

    s2, b2 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "density_matrix_zne", "params": {"num_qubits": 5}})
    assert s2 == 200
    assert b2["zne_extrapolations"]["best_error_reduction_factor"] > 5.0

    s3, b3 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "qml_reuploading", "params": {"epochs": 22}})
    assert s3 == 200
    assert len(b3["decision_grid"]["probs"]) == 16
    assert b3["deep_reuploading"]["test_accuracy"] > 0.88

    s4, b4 = client.request("POST", "/api/v1/algorithms/advanced", json_body={"mode": "sabre_matrix"})
    assert s4 == 200
    assert b4["avg_o3_fidelity_gain_pct"] > 0.0
