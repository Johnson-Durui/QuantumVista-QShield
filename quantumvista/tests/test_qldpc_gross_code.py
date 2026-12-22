"""
QuantumVista Cloud v4.4 — IBM Nature 2024 Bivariate Bicycle qLDPC ([[72,12,6]] & [[144,12,12]] Gross Code)
                          and C++20 OpenMP Min-Sum BP + OSD-CS2 Verification Suite
=============================================================================================================
"""

from __future__ import annotations

import numpy as np

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.qec import BivariateBicycleCode, run_qldpc_bposd_study
from tests.test_cloud_v4_inprocess import InProcessCloudClient


def test_ibm_bivariate_bicycle_exact_css_algebra_and_overhead() -> None:
    c72 = BivariateBicycleCode("bb_72_12_6")
    assert c72.num_data == 72
    assert c72.num_logical == 12
    assert c72.rank_hx == 30 and c72.rank_hz == 30
    assert c72.check_weight == 6
    assert int(np.sum((c72.hx.astype(np.int32) @ c72.hz.T.astype(np.int32)) % 2)) == 0
    assert int(np.sum((c72.hx.astype(np.int32) @ c72.logical_z.T.astype(np.int32)) % 2)) == 0

    gross = BivariateBicycleCode("bb_144_12_12_gross")
    assert gross.num_data == 144
    assert gross.num_logical == 12
    assert gross.rank_hx == 66 and gross.rank_hz == 66
    assert gross.check_weight == 6
    assert int(np.sum((gross.hx.astype(np.int32) @ gross.hz.T.astype(np.int32)) % 2)) == 0
    assert int(np.sum((gross.hx.astype(np.int32) @ gross.logical_z.T.astype(np.int32)) % 2)) == 0
    # Gross code uses ~10x fewer total physical qubits than 12 copies of d=11 surface code!
    assert gross.summary()["surface_code_comparison"]["physical_qubit_reduction_factor"] >= 10.0


def test_cpp20_bposd_suppresses_gross_code_below_pure_bp_and_72q() -> None:
    r72 = run_qldpc_bposd_study("bb_72_12_6", error_rates=(0.02, 0.04), trials_per_point=1500, seed=2026)
    r144 = run_qldpc_bposd_study("bb_144_12_12_gross", error_rates=(0.02, 0.04), trials_per_point=1500, seed=2026)

    pt72_04 = r72["curve"][1]
    pt144_04 = r144["curve"][1]
    # 1. Distance-12 Gross code strongly beats Distance-6 [[72,12,6]] at p=0.04
    assert pt144_04["bposd1_block_ler"] < pt72_04["bposd1_block_ler"] * 0.4
    # 2. BP+OSD-CS2 strictly beats pure BP on Gross code at p=0.04
    assert pt144_04["bposd1_block_ler"] < pt144_04["bp_only_block_ler"] * 0.65
    # 3. Very low per-logical-qubit error rate at p=0.02 (< 0.001)
    assert r144["curve"][0]["per_logical_qubit_ler"] < 0.001


def test_qldpc_inprocess_api_endpoint(tmp_path) -> None:
    app = create_cloud_app(database_url=f"sqlite:///{(tmp_path / 'qldpc.db').as_posix()}")
    client = InProcessCloudClient(app)
    status, body = client.request(
        "POST",
        "/api/v1/qec/qldpc",
        json_body={"mode": "qldpc_gross", "params": {"spec_id": "bb_144_12_12_gross", "trials_per_point": 400}},
    )
    assert status == 200
    assert body["code"]["k_logical_qubits"] == 12
    assert body["code"]["surface_code_comparison"]["physical_qubit_reduction_factor"] >= 10.0
