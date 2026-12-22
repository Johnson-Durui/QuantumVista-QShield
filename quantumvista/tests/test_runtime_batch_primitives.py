"""
QuantumVista Cloud Enterprise v6.0 — Batch Primitives Runtime V2 (Sampler/Estimator PUBs) Tests
===============================================================================================

Verifies:
  1. Heterogeneous C++20 engine auto-routing across Stabilizer, SoA AVX2 Statevector, and Kraus Density Matrix.
  2. SHA-256 compilation cache deduplication (`compile_cache_hits >= 1`) across identical QASM workloads.
  3. Exact Pauli expectation accuracy (`<ZZ>`, `<XX>`, `<YY>`) for both ideal SV and noisy Kraus DM Estimator PUBs.
  4. FastAPI `POST /api/v1/runtime/batch-execute` HTTP 200 + strict RFC 8259 JSON (`allow_nan=False`) + HTTP 400 on invalid primitive.
"""

from __future__ import annotations

import json
from pathlib import Path

from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.runtime import execute_runtime_batch_pubs
from tests.test_cloud_v4_inprocess import InProcessCloudClient

BELL_QASM = """
OPENQASM 2.0;
include "qelib1.inc";
qreg q[2];
h q[0];
cx q[0], q[1];
""".strip()

NON_CLIFFORD_QASM = """
OPENQASM 2.0;
include "qelib1.inc";
qreg q[2];
ry(1.5707963267948966) q[0];
cx q[0], q[1];
""".strip()

ASYM_X0_QASM = """
OPENQASM 2.0;
include "qelib1.inc";
qreg q[2];
x q[0];
""".strip()


def test_batch_runtime_heterogeneous_routing_and_cache_dedup():
    pubs = [
        {"pub_id": "bell_cliff_1", "primitive": "sampler", "qasm": BELL_QASM, "shots": 512},
        # Identical QASM string triggers SHA-256 compile cache hit!
        {
            "pub_id": "bell_noisy_est",
            "primitive": "estimator",
            "qasm": BELL_QASM,
            "noisy": True,
            "observables": [
                {"pauli": "ZZ", "coeff": 0.5},
                {"pauli": "XX", "coeff": 0.5},
                {"pauli": "YY", "coeff": -0.5},
            ],
        },
        {
            "pub_id": "noncliff_ideal_est",
            "primitive": "estimator",
            "qasm": NON_CLIFFORD_QASM,
            "observables": [
                {"pauli": "ZZ", "coeff": 1.0},
                {"pauli": "XX", "coeff": 1.0},
            ],
        },
        {"pub_id": "bell_noisy_samp", "primitive": "sampler", "qasm": BELL_QASM, "noisy": True, "shots": 256},
        {"pub_id": "asym_x0_cliff", "primitive": "sampler", "qasm": ASYM_X0_QASM, "shots": 128},
    ]

    res = execute_runtime_batch_pubs(pubs=pubs, backend_id="wukong_12q_grid", opt_level=3, seed=2026)
    assert res["total_pubs"] == 5
    assert res["compile_cache_hits"] == 2
    assert res["compile_cache_hit_ratio"] == 0.4

    hist = res["engine_routing_histogram"]
    assert hist["cpp20_bitpacked_popcnt_stabilizer"] == 2
    assert hist["cpp20_exact_kraus_density_matrix"] == 2
    assert hist["cpp20_soa_avx2_statevector"] == 1

    r0, r1, r2, r3, r4 = res["results"]
    # 1. Pure Clifford Bell state routed to Stabilizer
    assert r0["routed_engine"] == "cpp20_bitpacked_popcnt_stabilizer"
    assert r0["compile_cache_hit"] is False
    assert set(r0["counts"].keys()) <= {"00", "11"}
    assert sum(r0["counts"].values()) == 512

    # 2. Noisy Bell Estimator routed to Kraus DM & hit compile cache; for |Phi+>: <ZZ>=+1, <XX>=+1, <YY>=-1
    assert r1["routed_engine"] == "cpp20_exact_kraus_density_matrix"
    assert r1["compile_cache_hit"] is True
    assert 0.90 < r1["noisy_telemetry"]["state_fidelity_vs_ideal"] < 1.0
    assert abs(r1["noisy_telemetry"]["trace"] - 1.0) < 1e-6
    # 0.5*(~1) + 0.5*(~1) - 0.5*(~-1) ~= 1.5 damped slightly by noise
    assert 1.35 < r1["expectation_value"] < 1.50

    # 3. Ideal non-Clifford Bell state via Ry(pi/2)+CX has exact <ZZ>=+1 and <XX>=+1 => sum=2.0
    assert r2["routed_engine"] == "cpp20_soa_avx2_statevector"
    assert abs(r2["expectation_value"] - 2.0) < 1e-5

    # 4. Noisy sampler produces valid shots sum
    assert r3["routed_engine"] == "cpp20_exact_kraus_density_matrix"
    assert r3["compile_cache_hit"] is True
    assert sum(r3["counts"].values()) == 256

    # 5. Bitstring LSB consistency: X(q0) must yield "01" (q1=0, q0=1), matching Statevector convention
    assert r4["counts"] == {"01": 128}
    assert r0["compilation"]["compiled_depth"] >= 1


def test_batch_runtime_fastapi_endpoint_and_validation(tmp_path: Path):
    db_file = tmp_path / "batch_runtime_test.db"
    app = create_cloud_app(database_url=f"sqlite:///{db_file.as_posix()}", require_auth=False, start_worker=False)
    client = InProcessCloudClient(app)

    try:
        status, body = client.request(
            "POST",
            "/api/v1/runtime/batch-execute",
            json_body={
                "backend_id": "wukong_12q_grid",
                "opt_level": 3,
                "seed": 2026,
                "pubs": [
                    {"pub_id": "ghz2", "primitive": "sampler", "qasm": BELL_QASM, "shots": 256},
                    {
                        "pub_id": "est2",
                        "primitive": "estimator",
                        "qasm": BELL_QASM,
                        "observables": [{"pauli": "ZZ", "coeff": 1.0}],
                    },
                ],
            },
        )
        assert status == 200
        # Strict RFC 8259 check (no NaN / Infinity)
        json.dumps(body, allow_nan=False)
        assert body["total_pubs"] == 2
        assert body["compile_cache_hits"] == 1
        assert abs(body["results"][1]["expectation_value"] - 1.0) < 1e-5

        # Invalid primitive must return HTTP 400
        bad_status, _bad_body = client.request(
            "POST",
            "/api/v1/runtime/batch-execute",
            json_body={
                "pubs": [{"pub_id": "bad", "primitive": "unknown_op", "qasm": BELL_QASM}],
            },
        )
        assert bad_status == 400
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()
