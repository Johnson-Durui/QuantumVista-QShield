"""
QuantumVista Cloud v4.0 — Zero-Socket In-Process FastAPI, RBAC & Full-Stack Verification Suite
==============================================================================================

Verifies every v3/v4 FastAPI endpoint, Pydantic v2 contract, multi-tenant API-Key RBAC (401/403),
compilation LRU cache hit/miss, C++20 HPC benchmarks, 2D/3D Surface Code, FIPS 203/204 PQC,
7 advanced algorithms, and the live Cloud -> QControlOS FPGA VM bridge with zero OS sockets.
"""

from __future__ import annotations

import inspect
import json
from typing import Any, Dict, Optional, Tuple

from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import PlainTextResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ValidationError

from quantumvista.cloud_api.app import create_cloud_app


class InProcessCloudClient:
    """Zero-socket FastAPI route & Depends(resolve_tenant) dispatcher."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app

    def request(
        self,
        method: str,
        path: str,
        json_body: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Tuple[int, Any]:
        method_up = method.upper()
        matched_route: Optional[APIRoute] = None
        path_params: Dict[str, Any] = {}

        for route in self.app.routes:
            if not isinstance(route, APIRoute) or method_up not in route.methods:
                continue
            m = route.path_regex.match(path)
            if m:
                matched_route = route
                path_params = m.groupdict()
                break

        if matched_route is None:
            return 404, {"detail": f"No route for {method_up} {path}"}

        sig = inspect.signature(matched_route.endpoint)
        body_map = {bp.name: bp.field_info.annotation for bp in matched_route.dependant.body_params}
        dep_names = {d.name for d in matched_route.dependant.dependencies if d.name}
        query = params or {}
        hdrs = {k.lower(): v for k, v in (headers or {}).items()}
        kwargs: Dict[str, Any] = {}

        try:
            for name, param in sig.parameters.items():
                ann = body_map.get(name, param.annotation)
                if name in dep_names or name in ("tenant", "_tenant"):
                    kwargs[name] = self.app.state.resolve_tenant(x_api_key=hdrs.get("x-api-key"))
                elif name in path_params:
                    raw = path_params[name]
                    kwargs[name] = int(raw) if param.annotation is int else raw
                elif isinstance(ann, type) and issubclass(ann, BaseModel):
                    kwargs[name] = ann.model_validate(json_body if json_body is not None else {})
                elif name in query:
                    val = query[name]
                    kwargs[name] = int(val) if param.annotation is int else val
                elif param.default is not inspect.Parameter.empty:
                    default_obj = param.default
                    kwargs[name] = default_obj.default if hasattr(default_obj, "default") else default_obj
        except ValidationError as exc:
            return 422, {"detail": exc.errors()}
        except HTTPException as exc:
            return exc.status_code, {"detail": exc.detail}

        try:
            res = matched_route.endpoint(**kwargs)
            if inspect.iscoroutine(res):
                # Close coroutine cleanly if async endpoint (covered by sync path below)
                res.close()
                raise RuntimeError("Use sync route or dedicated async test")
            if isinstance(res, PlainTextResponse):
                return res.status_code, res.body.decode("utf-8")
            encoded = jsonable_encoder(res)
            json.dumps(encoded)
            return matched_route.status_code or 200, encoded
        except HTTPException as exc:
            return exc.status_code, {"detail": exc.detail}


def test_cloud_v4_rbac_and_auth_enforcement():
    app = create_cloud_app(database_url="sqlite:///:memory:", require_auth=True, start_worker=False)
    client = InProcessCloudClient(app)

    # Missing API key -> 401
    code, _ = client.request("GET", "/api/v1/auth/keys")
    assert code == 401

    # Invalid API key -> 401
    code, _ = client.request("GET", "/api/v1/auth/keys", headers={"X-API-Key": "invalid-key-123"})
    assert code == 401

    # Built-in demo admin key -> 200 + can mint researcher key (201)
    admin_hdr = {"X-API-Key": app.state.repo.DEMO_API_KEY}
    code, keys_res = client.request("GET", "/api/v1/auth/keys", headers=admin_hdr)
    assert code == 200 and len(keys_res["keys"]) >= 1

    code, minted = client.request(
        "POST",
        "/api/v1/auth/keys",
        json_body={"tenant_id": "lab-researcher-1", "role": "researcher", "rate_limit_rpm": 60},
        headers=admin_hdr,
    )
    assert code == 201 and minted["api_key"]

    # Researcher key can read keys (200) but CANNOT issue new keys (403 Forbidden)
    res_hdr = {"X-API-Key": minted["api_key"]}
    code, _ = client.request("GET", "/api/v1/auth/keys", headers=res_hdr)
    assert code == 200
    code, _ = client.request(
        "POST",
        "/api/v1/auth/keys",
        json_body={"tenant_id": "evil-tenant", "role": "admin"},
        headers=res_hdr,
    )
    assert code == 403

    app.state.jobs.shutdown()
    app.state.repo.close()


def test_cloud_v4_all_endpoints_end_to_end():
    app = create_cloud_app(database_url="sqlite:///:memory:", require_auth=False, start_worker=False)
    client = InProcessCloudClient(app)

    # 1. Health, Metrics & Backends
    code, h = client.request("GET", "/api/v1/health")
    assert code == 200
    assert h["version"] == "9.0.0"
    assert h["cpp20_core"]["native_cpp_loaded"] is True
    assert isinstance(h["qcontrolos_bridge_connected"], bool)

    code, bks = client.request("GET", "/api/v1/backends")
    assert code == 200 and len(bks["backends"]) >= 3
    code_404, _ = client.request("GET", "/api/v1/backends/nonexistent_qpu")
    assert code_404 == 404

    # 2. SABRE O0..O3 Compile Cache MISS -> HIT
    comp_body = {"backend_id": "wukong_12q_grid", "opt_level": 3, "compare_all_levels": True}
    code, c1 = client.request("POST", "/api/v1/compile", comp_body)
    assert code == 200 and c1["cache_hit"] is False and len(c1["level_comparison"]) == 4
    code, c2 = client.request("POST", "/api/v1/compile", comp_body)
    assert code == 200 and c2["cache_hit"] is True

    # 3. OpenQASM 3.0 & Multi-SDK IR (PennyLane / Cirq / Qiskit)
    code, demo = client.request("GET", "/api/v1/qasm3/demo")
    assert code == 200 and "syndrome_loop_demo" in demo

    code, q3_sim = client.request("POST", "/api/v1/qasm3/simulate", {"qasm3": demo["syndrome_loop_demo"], "shots": 128})
    assert code == 200 and q3_sim["num_qubits"] == 4

    code, pl_ir = client.request(
        "POST",
        "/api/v1/interop/convert",
        {"source_format": "openqasm3", "target_format": "pennylane_json", "content": demo["qasm3"]},
    )
    assert code == 200 and pl_ir["output"]["schema"] == "quantumvista.pennylane-tape.v1"

    code, cirq_ir = client.request(
        "POST",
        "/api/v1/interop/convert",
        {"source_format": "pennylane_json", "target_format": "cirq_json", "content": pl_ir["output"]},
    )
    assert code == 200 and cirq_ir["output"]["schema"] == "quantumvista.cirq-circuit.v1"

    # 4. C++20 HPC Heterogeneous Simulators Benchmark
    code, cpp_b = client.request(
        "POST",
        "/api/v1/benchmark/cpp-sim",
        {"max_sv_qubits": 14, "stabilizer_qubits": 256, "mps_qubits": 24},
    )
    assert code == 200
    assert cpp_b["stabilizer_benchmark"]["ghz_triple_correlation"] == 1.0
    assert cpp_b["mps_benchmark"]["qubits"] == 24

    # 5. 2D/3D Rotated Surface Code (MWPM vs Union-Find + Threshold + 3D Spacetime)
    code, sc = client.request("POST", "/api/v1/qec/surface-code", {"distance": 5, "injected_errors": {"6": "Y"}, "decoder": "both"})
    assert code == 200
    assert sc["decoders"]["mwpm"]["logical_preserved"] is True
    assert sc["decoders"]["union_find"]["logical_preserved"] is True

    code, st_th = client.request(
        "POST",
        "/api/v1/qec/surface-threshold",
        {"distances": [3, 5], "error_rates": [0.03, 0.14], "trials_per_point": 60},
    )
    assert code == 200 and "d3" in st_th["curves"] and "d5" in st_th["curves"]

    code, st_3d = client.request("POST", "/api/v1/qec/spacetime", {"distance": 3, "rounds": 3, "p_data": 0.02, "p_meas": 0.02, "trials": 60})
    assert code == 200 and st_3d["logical_error_rate"] < 0.25

    # 6. NIST FIPS 203 ML-KEM + FIPS 204 ML-DSA + Hybrid QKD-PQC + Shor Estimator
    code, pqc = client.request("POST", "/api/v1/security/pqc", {"kem_variant": "ML-KEM-768", "dsa_variant": "ML-DSA-44", "include_constant_time_profile": True})
    assert code == 200
    assert pqc["ml_kem"]["keys_match"] is True
    assert pqc["ml_dsa_receipt"]["signature_valid"] is True
    assert len(pqc["shor_cryptanalysis"]["schemes"]) >= 7

    code, hyb = client.request("POST", "/api/v1/security/hybrid-qkd-pqc", {"kem_variant": "ML-KEM-768", "dsa_variant": "ML-DSA-44", "e91_pairs": 1200})
    assert code == 200 and hyb["hybrid_session"]["session_established"] is True
    assert hyb["key_pool_entry"] is not None

    # 7. All 11 Advanced Quantum Algorithms & C++20 Accelerators
    for mode in (
        "qpe", "hhl", "adapt_vqe", "fermion_jw_bk", "barren_plateau", "error_mitigation",
        "linear_xeb", "h2_dissociation_pes", "maxcut_qaoa", "circuit_level_dem", "pqc_ntt_cpp",
    ):
        code, alg_res = client.request("POST", "/api/v1/algorithms/advanced", {"mode": mode, "params": {}})
        assert code == 200, f"Advanced algorithm '{mode}' failed with {code}: {alg_res}"

    # 8. Pure-software standalone or live QControlOS FPGA bridge
    code, br = client.request("POST", "/api/v1/hardware/dispatch-qcontrol", {"shots": 256, "optimization_level": 3})
    assert code == 200
    assert br["bridge_mode"] in ("live_qcontrolos_cpp20_fpga_vm", "standalone_emulated_pulse_twin")
    assert br["qcontrolos_hil_vm"]["executed_cycles"] > 0

    # 9. Prometheus /metrics exposition & 422 validation
    code, prom_text = client.request("GET", "/metrics")
    assert code == 200 and "qv_surface_code_runs_total" in prom_text and "qv_qcontrol_dispatches_total" in prom_text

    code_422, _ = client.request("POST", "/api/v1/qec/surface-code", {"distance": 2})
    assert code_422 == 422

    app.state.jobs.shutdown()
    app.state.repo.close()
