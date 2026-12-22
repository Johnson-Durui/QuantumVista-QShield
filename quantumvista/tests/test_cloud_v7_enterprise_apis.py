"""
QuantumVista Cloud Enterprise v7.0 — Comprehensive Zero-Socket In-Process API Verification Suite
================================================================================================

Tests every new v7.0 enterprise endpoint, Pydantic v2 validation (400/404/422), persistence,
strict RFC-8259 JSON serializability (`allow_nan=False`), and version parity with zero OS sockets:
  1. Persistent Saved Workspaces / Circuit Projects CRUD + 4 seeded engineering templates.
  2. QPU Coupling-Map Topology & Live Calibration Telemetry (`GET /api/v1/backends/topology`,
     `GET /api/v1/backends/{backend_id}/calibration`).
  3. Interactive Transpiler Inspector (`POST /api/v1/compiler/inspect`) with 7-Pass SABRE + ZX-Calculus.
  4. Enterprise Job Lifecycle Replay & JSON/CSV Export (`POST /api/v1/jobs/{id}/replay`,
     `GET /api/v1/jobs/{id}/export?format=json|csv`).
  5. Platform Diagnostics Doctor (`GET /api/v1/system/doctor`) & Enriched Bridge Dispatch
     (`POST /api/v1/bridge/dispatch` with Q1ASM, 6-Invariant OpenPulse safety gate, waveforms, HIL shots).
  6. 50-Mode Structured Domain Solvers Catalog (`GET /api/v1/solvers/catalog`) parity verification.
  7. Runtime V2 `execution_mode` overrides & string observables support.
  8. Version 7.0.0 parity across package, OpenAPI, health, metrics, and CLI doctor.
"""

from __future__ import annotations

import csv
import inspect
import io
import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, get_args, get_origin

from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ValidationError

import quantumvista
from quantumvista.cli import run_doctor_check
from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.cloud_api.compiler_inspector import parse_qasm_circuit
from quantumvista.cloud_api.storage import CloudRepository
from tests.test_all_50_frontier_labs_e2e import ALL_50_FRONTIER_MODES


class InProcessCloudV7Client:
    """Zero-socket FastAPI route dispatcher supporting both sync and async endpoints + Responses."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app

    @staticmethod
    def _unwrap_model_type(ann: Any) -> Optional[type[BaseModel]]:
        if isinstance(ann, type) and issubclass(ann, BaseModel):
            return ann
        origin = get_origin(ann)
        if origin is not None:
            for arg in get_args(ann):
                if isinstance(arg, type) and issubclass(arg, BaseModel):
                    return arg
        return None

    def request(
        self,
        method: str,
        path: str,
        json_body: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Tuple[int, Any, Dict[str, str]]:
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
            return 404, {"detail": f"No route for {method_up} {path}"}, {}

        sig = inspect.signature(matched_route.endpoint)
        body_map = {bp.name: bp.field_info.annotation for bp in matched_route.dependant.body_params}
        dep_names = {d.name for d in matched_route.dependant.dependencies if d.name}
        query = params or {}
        hdrs = {k.lower(): v for k, v in (headers or {}).items()}
        kwargs: Dict[str, Any] = {}

        try:
            for name, param in sig.parameters.items():
                ann = body_map.get(name, param.annotation)
                model_cls = self._unwrap_model_type(ann)
                if name in dep_names or name in ("tenant", "_tenant"):
                    kwargs[name] = self.app.state.resolve_tenant(x_api_key=hdrs.get("x-api-key"))
                elif name in path_params:
                    raw = path_params[name]
                    kwargs[name] = int(raw) if param.annotation is int else raw
                elif model_cls is not None:
                    if json_body is None and param.default is not inspect.Parameter.empty:
                        default_obj = param.default
                        kwargs[name] = default_obj.default if hasattr(default_obj, "default") else default_obj
                    else:
                        kwargs[name] = model_cls.model_validate(json_body if json_body is not None else {})
                elif name in query:
                    val = query[name]
                    kwargs[name] = int(val) if param.annotation is int else val
                elif param.default is not inspect.Parameter.empty:
                    default_obj = param.default
                    kwargs[name] = default_obj.default if hasattr(default_obj, "default") else default_obj
        except ValidationError as exc:
            return 422, {"detail": exc.errors()}, {}
        except HTTPException as exc:
            return exc.status_code, {"detail": exc.detail}, {}

        try:
            res = matched_route.endpoint(**kwargs)
            if inspect.iscoroutine(res):
                try:
                    while True:
                        res.send(None)
                except StopIteration as stop:
                    res = stop.value
            if isinstance(res, PlainTextResponse):
                resp_headers = {k.lower(): v for k, v in res.headers.items()}
                return res.status_code, res.body.decode("utf-8"), resp_headers
            if isinstance(res, JSONResponse):
                resp_headers = {k.lower(): v for k, v in res.headers.items()}
                decoded = json.loads(res.body.decode("utf-8"))
                json.dumps(decoded, allow_nan=False)
                return res.status_code, decoded, resp_headers
            encoded = jsonable_encoder(res)
            json.dumps(encoded, allow_nan=False)
            return matched_route.status_code or 200, encoded, {}
        except HTTPException as exc:
            return exc.status_code, {"detail": exc.detail}, {}


def test_workspaces_circuits_crud_seeding_and_validation(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'qv7_workspaces.db').as_posix()}"
    app = create_cloud_app(database_url=db_url, require_auth=False, start_worker=False)
    client = InProcessCloudV7Client(app)

    try:
        # 1. Empty DB seeds 4 engineering starter templates
        code, listed, _ = client.request("GET", "/api/v1/workspaces/circuits")
        assert code == 200
        assert listed["total"] == 4
        names = {c["name"] for c in listed["circuits"]}
        assert names == {
            "Bell-GHZ Entanglement Benchmark",
            "QAOA MaxCut 4Q",
            "H2 VQE Ansatz",
            "3Q Bit-Flip QEC Encoder",
        }
        for c in listed["circuits"]:
            qc = parse_qasm_circuit(c["qasm"])
            assert qc.num_qubits == c["num_qubits"]
            assert len(qc.ops) == c["gate_count"]
            assert c["is_template"] is True

        # Filter by tag & search
        code, tagged, _ = client.request("GET", "/api/v1/workspaces/circuits", params={"tag": "qaoa"})
        assert code == 200 and tagged["total"] == 1 and tagged["circuits"][0]["name"] == "QAOA MaxCut 4Q"

        code, searched, _ = client.request("GET", "/api/v1/workspaces/circuits", params={"search": "VQE"})
        assert code == 200 and searched["total"] == 1 and searched["circuits"][0]["name"] == "H2 VQE Ansatz"

        # 2. Create a custom circuit project (201)
        custom_qasm = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[3];\nh q[0];\ncx q[0],q[1];\nt q[2];\ncx q[1],q[2];'
        code, created_res, _ = client.request(
            "POST",
            "/api/v1/workspaces/circuits",
            json_body={
                "name": "3Q T-Injection Telemetry Probe",
                "description": "Custom 3-qubit routing probe",
                "qasm": custom_qasm,
                "backend_id": "heron_12q_heavyhex",
                "tags": ["telemetry", "clifford-t"],
            },
        )
        assert code == 201
        circ = created_res["circuit"]
        cid = circ["id"]
        assert circ["num_qubits"] == 3 and circ["gate_count"] == 4 and circ["is_template"] is False

        # GET single
        code, fetched, _ = client.request("GET", f"/api/v1/workspaces/circuits/{cid}")
        assert code == 200 and fetched["circuit"]["name"] == "3Q T-Injection Telemetry Probe"

        # 3. Update metadata & QASM (PUT 200)
        updated_qasm = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0],q[1];'
        code, updated_res, _ = client.request(
            "PUT",
            f"/api/v1/workspaces/circuits/{cid}",
            json_body={"name": "2Q Bell Probe Updated", "qasm": updated_qasm, "tags": ["bell"]},
        )
        assert code == 200
        assert updated_res["circuit"]["name"] == "2Q Bell Probe Updated"
        assert updated_res["circuit"]["num_qubits"] == 2
        assert updated_res["circuit"]["gate_count"] == 2
        assert updated_res["circuit"]["tags"] == ["bell"]

        # 4. Validation errors: bad QASM (400), unknown backend (400), missing name (422), missing id (404)
        c_bad_qasm, _, _ = client.request(
            "POST",
            "/api/v1/workspaces/circuits",
            json_body={"name": "Bad QASM", "qasm": "NOT VALID QUANTUM CODE AT ALL"},
        )
        assert c_bad_qasm == 400

        c_bad_bk, _, _ = client.request(
            "POST",
            "/api/v1/workspaces/circuits",
            json_body={"name": "Bad BK", "qasm": updated_qasm, "backend_id": "nonexistent_qpu"},
        )
        assert c_bad_bk == 400

        c_422, _, _ = client.request(
            "POST",
            "/api/v1/workspaces/circuits",
            json_body={"name": "", "qasm": updated_qasm},
        )
        assert c_422 == 422

        # Whitespace-only name must be rejected on both POST and PUT (422)
        c_ws_post, _, _ = client.request(
            "POST",
            "/api/v1/workspaces/circuits",
            json_body={"name": "   \t  ", "qasm": updated_qasm},
        )
        assert c_ws_post == 422

        c_ws_put, _, _ = client.request(
            "PUT",
            f"/api/v1/workspaces/circuits/{cid}",
            json_body={"name": "   "},
        )
        assert c_ws_put == 422

        c_404, _, _ = client.request("GET", "/api/v1/workspaces/circuits/circ-does-not-exist")
        assert c_404 == 404

        c_put_404, _, _ = client.request(
            "PUT",
            "/api/v1/workspaces/circuits/circ-does-not-exist",
            json_body={"name": "Nope"},
        )
        assert c_put_404 == 404

        # 5. Delete circuit (200) + repeat DELETE (404)
        code, del_res, _ = client.request("DELETE", f"/api/v1/workspaces/circuits/{cid}")
        assert code == 200 and del_res["deleted"] is True and del_res["circuit_id"] == cid

        code_again, _, _ = client.request("DELETE", f"/api/v1/workspaces/circuits/{cid}")
        assert code_again == 404

        # Re-opening repository does not duplicate seeded starters
        repo2 = CloudRepository(database_url=db_url)
        try:
            assert len(repo2.list_workspace_circuits()) == 4
        finally:
            repo2.close()
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_backends_topology_calibration_and_live_refresh(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv7_topo.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        # Topology route must NOT be shadowed by /backends/{backend_id}
        code, topo, _ = client.request("GET", "/api/v1/backends/topology")
        assert code == 200
        assert topo["default_backend_id"] == "wukong_12q_grid"
        bmap = {b["backend_id"]: b for b in topo["backends"]}
        assert {"wukong_12q_grid", "heron_12q_heavyhex", "aria_10q_iontrap"} <= set(bmap.keys())

        wk = bmap["wukong_12q_grid"]
        assert wk["status"] == "ONLINE"
        assert len(wk["nodes"]) == 12
        assert len(wk["edges"]) == 17
        for node in wk["nodes"]:
            assert 0.0 <= node["x"] <= 1.0 and 0.0 <= node["y"] <= 1.0
            assert node["t1_us"] > 0 and node["t2_us"] > 0
            assert 0.0 <= node["readout_error"] < 1.0
            assert 0.0 <= node["gate_1q_error"] < 1.0
        for edge in wk["edges"]:
            assert edge["source"] == edge["u"] and edge["target"] == edge["v"]
            assert 0.0 < edge["gate_2q_error"] < 0.2

        # Degraded corner qubits Q0 & Q11 properly flagged
        node_by_id = {n["qubit_id"]: n for n in wk["nodes"]}
        assert node_by_id[0]["status"] == "degraded"
        assert node_by_id[11]["status"] == "degraded"
        assert node_by_id[5]["status"] == "nominal"

        # Live calibration updates per-backend calibration telemetry
        c_cal, cal_res, _ = client.request("POST", "/api/v1/calibrate", {"backend_id": "wukong_12q_grid", "qubit_id": 5})
        assert c_cal == 200
        fitted_t1 = round(float(cal_res["calibration"]["fitted_t1_us"]), 2)

        code, single, _ = client.request("GET", "/api/v1/backends/wukong_12q_grid/calibration")
        assert code == 200
        assert len(single["recent_calibrations"]) >= 1
        q5 = next(n for n in single["nodes"] if n["qubit_id"] == 5)
        assert q5["t1_us"] == fitted_t1

        # Unknown backend -> 404
        c_404, _, _ = client.request("GET", "/api/v1/backends/unknown_qpu/calibration")
        assert c_404 == 404
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_compiler_inspect_pipeline_zx_and_validation(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv7_comp.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        # Circuit with redundant H-X-H, T-Tdg, and CX-CX cancellation opportunities
        redundant_qasm = (
            'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\n'
            "h q[0];\nt q[0];\ncx q[0],q[1];\nt q[0];\ncx q[0],q[1];\ntdg q[0];\ntdg q[0];\n"
            "h q[1];\nx q[1];\nh q[1];\nz q[1];\n"
            "cx q[0],q[3];\n"
        )

        code, res_no_zx, _ = client.request(
            "POST",
            "/api/v1/compiler/inspect",
            {"qasm": redundant_qasm, "backend_id": "wukong_12q_grid", "opt_level": 3, "enable_zx": False},
        )
        assert code == 200
        assert res_no_zx["enable_zx"] is False
        assert res_no_zx["zx_summary"] is None
        assert len(res_no_zx["passes"]) == 7
        assert len(res_no_zx["level_comparison"]) == 4
        assert len(res_no_zx["routing"]["initial_layout"]) == 4
        assert len(res_no_zx["routing"]["final_layout"]) == 4
        assert res_no_zx["compiled_qasm"].startswith("OPENQASM 2.0;")
        assert len(res_no_zx["gate_timeline"]) > 0
        assert res_no_zx["statevector_preview"]["computed"] is True
        assert len(res_no_zx["statevector_preview"]["bloch_vectors"]) == 4

        code, res_zx, _ = client.request(
            "POST",
            "/api/v1/compiler/inspect",
            {"qasm": redundant_qasm, "backend_id": "wukong_12q_grid", "opt_level": 3, "enable_zx": True},
        )
        assert code == 200
        assert res_zx["zx_summary"] is not None
        assert res_zx["zx_summary"]["verified_exact"] is True
        assert res_zx["zx_summary"]["verified_exact_unitary_fidelity"] > 1.0 - 1e-10
        zx_pass = res_zx["passes"][0]
        assert zx_pass["pass_id"] == "zx_calculus" and zx_pass["enabled"] is True
        assert zx_pass["gates_after"] < zx_pass["gates_before"]

        # Verify all 4 seeded starter circuits compile cleanly
        _, listed, _ = client.request("GET", "/api/v1/workspaces/circuits")
        for starter in listed["circuits"]:
            c_st, st_rep, _ = client.request(
                "POST",
                "/api/v1/compiler/inspect",
                {"qasm": starter["qasm"], "backend_id": starter["backend_id"], "opt_level": 3, "enable_zx": True},
            )
            assert c_st == 200, f"Starter '{starter['name']}' failed compiler inspect: {st_rep}"
            assert st_rep["routing"]["estimated_fidelity"] > 0.0

        # OpenQASM 3.0 input works cleanly
        qasm3_src = 'OPENQASM 3.0;\ninclude "stdgates.inc";\nqubit[2] q;\nh q[0];\ncx q[0], q[1];'
        c_q3, rep_q3, _ = client.request("POST", "/api/v1/compiler/inspect", {"qasm": qasm3_src, "opt_level": 2})
        assert c_q3 == 200 and rep_q3["original"]["num_qubits"] == 2

        # Malformed QASM arity/syntax regression checks (must be HTTP 400, never 500)
        for bad_qasm in (
            "OPENQASM 2.0; qreg q[2]; cx q[0];",
            "OPENQASM 2.0; qreg q[2]; rx() q[0];",
            "OPENQASM 2.0; qreg q[2]; rx(1++/) q[0];",
            "OPENQASM 2.0; qreg q[2]; rx(1/0) q[0];",
            "OPENQASM 2.0; qreg q[2]; u3(1.0) q[0];",
            "OPENQASM 2.0; qreg q[2]; ccx q[0],q[1];",
            "OPENQASM 2.0; qreg q[2]; swap q[0];",
            "OPENQASM 2.0; qreg q[2]; cx q[0], q[0];",
            "OPENQASM 2.0; qreg q[3]; ccx q[0], q[0], q[1];",
            "OPENQASM 3.0; qubit[2] q; rx() q[0];",
            "OPENQASM 3.0; qubit[2] q; rx(1/0) q[0];",
            "OPENQASM 3.0; qubit[2] q; rx(10**1000) q[0];",
            "OPENQASM 3.0; qubit[2] q; cx q[0];",
            "OPENQASM 3.0;\nqubit[2] q;\ncx q[0], q[0];",
            "OPENQASM 3.0;\nqubit[2] q;\ncz q[1], q[1];",
            "OPENQASM 3.0;\nqubit[2] q;\nswap q[0], q[0];",
            "OPENQASM 3.0;\nqubit[3] q;\nccx q[0], q[1], q[0];",
        ):
            c_ws, _, _ = client.request(
                "POST",
                "/api/v1/workspaces/circuits",
                json_body={"name": "Malformed", "qasm": bad_qasm},
            )
            assert c_ws == 400, f"Expected 400 on workspace create for {bad_qasm}, got {c_ws}"
            c_ci, _, _ = client.request("POST", "/api/v1/compiler/inspect", json_body={"qasm": bad_qasm})
            assert c_ci == 400, f"Expected 400 on compiler inspect for {bad_qasm}, got {c_ci}"

        # SQL injection resilience on workspace filters & lookup
        sqli = "' OR '1'='1; DROP TABLE workspace_circuits; --"
        c_sq1, res_sq1, _ = client.request("GET", "/api/v1/workspaces/circuits", params={"search": sqli, "tag": sqli})
        assert c_sq1 == 200 and res_sq1["total"] == 0
        c_sq2, _, _ = client.request("GET", f"/api/v1/workspaces/circuits/{sqli}")
        assert c_sq2 == 404
        # Table intact after SQLi probe
        c_after, listed_after, _ = client.request("GET", "/api/v1/workspaces/circuits")
        assert c_after == 200 and listed_after["total"] == 4

        # Validation: malformed QASM (400), too wide for 12Q QPU (400), unknown backend (404), bad opt_level (422)
        c_bad, _, _ = client.request("POST", "/api/v1/compiler/inspect", {"qasm": "OPENQASM 2.0; invalid_gate x;"})
        assert c_bad == 400

        c_wide, _, _ = client.request(
            "POST",
            "/api/v1/compiler/inspect",
            {"qasm": 'OPENQASM 2.0;\nqreg q[14];\nh q[0];', "backend_id": "wukong_12q_grid"},
        )
        assert c_wide == 400

        c_404, _, _ = client.request(
            "POST",
            "/api/v1/compiler/inspect",
            {"qasm": qasm3_src, "backend_id": "missing_qpu"},
        )
        assert c_404 == 404

        c_422, _, _ = client.request(
            "POST",
            "/api/v1/compiler/inspect",
            {"qasm": qasm3_src, "opt_level": 9},
        )
        assert c_422 == 422
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_jobs_replay_and_export_json_csv(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv7_jobs.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        # 1. Submit initial CIRCUIT_QASM job synchronously
        code, sub, _ = client.request(
            "POST",
            "/api/v1/jobs",
            json_body={
                "job_type": "CIRCUIT_QASM",
                "job_name": "bell_verify_v7",
                "backend_id": "wukong_12q_grid",
                "opt_level": 3,
                "shots": 512,
                "run_sync": True,
                "payload": {"qasm": 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0],q[1];'},
            },
        )
        assert code == 201
        orig_job = sub["job"]
        orig_id = orig_job["job_id"]
        assert orig_job["status"] == "COMPLETED"

        # 2. Replay with default empty body (201)
        code, rep1, _ = client.request("POST", f"/api/v1/jobs/{orig_id}/replay")
        assert code == 201
        assert rep1["replayed_from"] == orig_id
        assert rep1["job"]["job_id"] != orig_id
        assert rep1["job"]["status"] == "COMPLETED"
        assert rep1["job"]["shots"] == 512

        # Replay with overridden backend & shots
        code, rep2, _ = client.request(
            "POST",
            f"/api/v1/jobs/{orig_id}/replay",
            json_body={"backend_id": "heron_12q_heavyhex", "shots": 256, "opt_level": 2, "run_sync": True},
        )
        assert code == 201
        assert rep2["job"]["backend_id"] == "heron_12q_heavyhex"
        assert rep2["job"]["shots"] == 256

        # Replay 404 & invalid backend 400
        c_404, _, _ = client.request("POST", "/api/v1/jobs/qvjob-nonexistent/replay")
        assert c_404 == 404
        c_400, _, _ = client.request("POST", f"/api/v1/jobs/{orig_id}/replay", json_body={"backend_id": "bad_qpu"})
        assert c_400 == 400

        # 3. Export JSON
        code, exp_json, hdrs_json = client.request("GET", f"/api/v1/jobs/{orig_id}/export", params={"format": "json"})
        assert code == 200
        assert exp_json["export_format"] == "json"
        assert exp_json["platform_version"] == "9.0.0"
        assert exp_json["job"]["job_id"] == orig_id
        assert len(exp_json["distribution"]) >= 2
        assert "attachment" in hdrs_json.get("content-disposition", "")

        # 4. Export CSV
        code, exp_csv, hdrs_csv = client.request("GET", f"/api/v1/jobs/{orig_id}/export", params={"format": "csv"})
        assert code == 200
        assert "text/csv" in hdrs_csv.get("content-type", "")
        rows = list(csv.reader(io.StringIO(exp_csv)))
        assert rows[0] == [
            "job_id",
            "backend_id",
            "job_type",
            "status",
            "bitstring_or_metric",
            "raw_probability",
            "mitigated_probability",
            "count_or_value",
        ]
        assert len(rows) >= 3
        assert rows[1][0] == orig_id

        # Export validation: invalid format (422) & unknown job (404)
        c_422, _, _ = client.request("GET", f"/api/v1/jobs/{orig_id}/export", params={"format": "xml"})
        assert c_422 == 422
        c_404_exp, _, _ = client.request("GET", "/api/v1/jobs/qvjob-missing/export", params={"format": "json"})
        assert c_404_exp == 404
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_system_doctor_and_enriched_bridge_dispatch(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv7_diag.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        # Trigger one tenant check so rate_limiter stats tracks an active tenant
        client.request("GET", "/api/v1/auth/keys")

        code, doc, _ = client.request("GET", "/api/v1/system/doctor")
        assert code == 200
        assert doc["healthy"] is True
        assert doc["version"] == "9.0.0"
        assert doc["pure_software_mode"] is True
        assert doc["exported_kernel_symbols"] == "26/26"
        assert len(doc["symbols_matrix"]) == 26
        assert all(s["loaded"] is True for s in doc["symbols_matrix"])
        assert doc["cpp_core_info"]["native_cpp_loaded"] is True
        assert doc["cpp_core_info"]["avx2_fma"] is True
        assert doc["storage"]["saved_circuits"] == 4
        assert doc["rate_limiter"]["active_tenants_tracked"] >= 1
        assert isinstance(doc["bridge"]["connected"], bool)
        assert doc["simulator_fabric"]["pure_software_ready"] is True

        # Enriched POST /api/v1/bridge/dispatch with both `qasm` alias and OpenQASM 2.0/3.0
        code, br, _ = client.request(
            "POST",
            "/api/v1/bridge/dispatch",
            json_body={
                "qasm": 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0],q[1];\nrz(0.785398) q[1];',
                "backend_id": "wukong_12q_grid",
                "opt_level": 3,
                "shots": 256,
            },
        )
        assert code == 200
        assert isinstance(br["qcontrolos_native_connected"], bool)
        assert br["bridge_mode"] in ("live_qcontrolos_cpp20_fpga_vm", "standalone_emulated_pulse_twin")
        assert isinstance(br["q1asm_preview"], str) and len(br["q1asm_preview"]) > 10
        sg = br["safety_gate"]
        assert sg["verdict"] == "SAFE_TO_EXECUTE"
        assert sg["all_passed"] is True
        assert sg["passed_count"] == 6 and sg["total_checks"] == 6
        wf = br["waveform_preview"]
        assert len(wf["time_ns"]) > 10
        assert len(wf["xy_i"]) == len(wf["time_ns"]) == len(wf["xy_q"]) == len(wf["z_flux"]) == len(wf["readout"])
        assert sum(br["hil_shot_counts"].values()) == 256

        # Unknown backend -> 404
        c_404, _, _ = client.request("POST", "/api/v1/bridge/dispatch", json_body={"backend_id": "nonexistent_qpu"})
        assert c_404 == 404
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_solvers_catalog_50_modes_parity_and_batch_execution_modes(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv7_solvers.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        code, cat, _ = client.request("GET", "/api/v1/solvers/catalog", params={"include_legacy": True})
        assert code == 200
        assert cat["total_solvers"] == 53
        assert cat["filtered_count"] == 53
        assert len(cat["solvers"]) == 53
        assert len(cat["domains"]) == 5

        domain_ids = {d["id"] for d in cat["domains"]}
        assert domain_ids == {"chemistry", "optimization", "many_body", "mitigation", "security"}
        assert sum(d["count"] for d in cat["domains"]) == 53

        # Exact parity with ALL_50_FRONTIER_MODES + 3 v9.0 Bitcoin cryptanalysis modes!
        catalog_modes = {s["mode"] for s in cat["solvers"]}
        expected_modes = {m for m, _ in ALL_50_FRONTIER_MODES} | {
            "shor_ecdlp_bitcoin",
            "grover_pow_preimage",
            "ftqc_bitcoin_resources",
        }
        assert catalog_modes == expected_modes

        # Zero tutorial / interview fluff in catalog metadata
        forbidden = ("通俗白话", "求职", "寻宝", "面试", "启蒙")
        serialized = json.dumps(cat, ensure_ascii=False)
        for bad_term in forbidden:
            assert bad_term not in serialized

        # Verify EVERY select option across all 50 catalog solvers executes live with HTTP 200
        for solver in cat["solvers"]:
            for pspec in solver.get("params_schema", []):
                if pspec.get("type") == "select":
                    for opt in pspec.get("options", []):
                        params_payload = dict(solver.get("default_params", {}))
                        params_payload[pspec["name"]] = opt
                        if solver["mode"] == "qldpc_gross":
                            params_payload["trials_per_point"] = 200
                        elif solver["mode"] == "bosonic_gkp_cat":
                            params_payload["grid_n"] = 21
                        c_opt, b_opt, _ = client.request(
                            "POST",
                            "/api/v1/algorithms/advanced",
                            json_body={"mode": solver["mode"], "params": params_payload},
                        )
                        assert c_opt == 200, (
                            f"Catalog select option '{opt}' for {solver['mode']}.{pspec['name']} "
                            f"failed with HTTP {c_opt}: {b_opt}"
                        )

        # Domain filter + invalid domain 400
        code, chem, _ = client.request("GET", "/api/v1/solvers/catalog", params={"domain": "chemistry"})
        assert code == 200 and chem["filtered_count"] == 7
        assert all(s["domain"] == "chemistry" for s in chem["solvers"])

        c_bad_dom, _, _ = client.request("GET", "/api/v1/solvers/catalog", params={"domain": "invalid_domain"})
        assert c_bad_dom == 400

        # Batch runtime execution_mode + string observables
        bell_qasm = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0],q[1];'
        code, batch, _ = client.request(
            "POST",
            "/api/v1/runtime/batch-execute",
            json_body={
                "backend_id": "wukong_12q_grid",
                "opt_level": 3,
                "pubs": [
                    {"pub_id": "force_sv", "primitive": "sampler", "execution_mode": "statevector", "qasm": bell_qasm, "shots": 256},
                    {"pub_id": "force_dm", "primitive": "estimator", "execution_mode": "density_matrix", "qasm": bell_qasm, "observables": ["ZZ", "XX"]},
                    {"pub_id": "force_stab", "primitive": "sampler", "execution_mode": "stabilizer", "qasm": bell_qasm, "shots": 256},
                ],
            },
        )
        assert code == 200
        r0, r1, r2 = batch["results"]
        assert r0["routed_engine"] == "cpp20_soa_avx2_statevector"
        assert r1["routed_engine"] == "cpp20_exact_kraus_density_matrix"
        assert len(r1["observable_terms"]) == 2
        assert r2["routed_engine"] == "cpp20_bitpacked_popcnt_stabilizer"

        # Invalid execution_mode -> 400
        c_bad_em, _, _ = client.request(
            "POST",
            "/api/v1/runtime/batch-execute",
            json_body={"pubs": [{"pub_id": "x", "primitive": "sampler", "execution_mode": "quantum_magic", "qasm": bell_qasm}]},
        )
        assert c_bad_em == 400
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_v7_rbac_and_all_starters_bridge_dispatch(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv7_rbac.db').as_posix()}",
        require_auth=True,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    admin_hdr = {"X-API-Key": app.state.repo.DEMO_API_KEY}

    try:
        # Unauthenticated calls to protected v7 endpoints must return 401
        c1, _, _ = client.request(
            "POST",
            "/api/v1/workspaces/circuits",
            json_body={"name": "Unauth", "qasm": 'OPENQASM 2.0;\nqreg q[2];\nh q[0];'},
        )
        c2, _, _ = client.request("POST", "/api/v1/compiler/inspect", json_body={"qasm": 'OPENQASM 2.0;\nqreg q[2];\nh q[0];'})
        c3, _, _ = client.request("POST", "/api/v1/bridge/dispatch", json_body={})
        c4, _, _ = client.request("POST", "/api/v1/jobs/qvjob-none/replay")
        assert (c1, c2, c3, c4) == (401, 401, 401, 401)

        # Authenticated dispatch of all 4 seeded starter templates through QControlOS bridge
        code, listed, _ = client.request("GET", "/api/v1/workspaces/circuits")
        assert code == 200 and listed["total"] == 4
        for starter in listed["circuits"]:
            c_br, br, _ = client.request(
                "POST",
                "/api/v1/bridge/dispatch",
                json_body={
                    "qasm": starter["qasm"],
                    "backend_id": starter["backend_id"],
                    "opt_level": 3,
                    "shots": 128,
                },
                headers=admin_hdr,
            )
            assert c_br == 200, f"Bridge dispatch failed on '{starter['name']}': {br}"
            assert br["safety_gate"]["verdict"] == "SAFE_TO_EXECUTE"
            assert br["safety_gate"]["all_passed"] is True
            assert len(br["q1asm_preview"]) > 0
            assert len(br["waveform_preview"]["time_ns"]) > 0

        # STABILIZER_GHZ job export CSV & JSON coverage
        c_job, sub, _ = client.request(
            "POST",
            "/api/v1/jobs",
            json_body={
                "job_type": "STABILIZER_GHZ",
                "job_name": "ghz_export_test",
                "backend_id": "wukong_12q_grid",
                "shots": 128,
                "run_sync": True,
                "payload": {"num_qubits": 16},
            },
            headers=admin_hdr,
        )
        assert c_job == 201
        jid = sub["job"]["job_id"]
        c_ej, ej, _ = client.request("GET", f"/api/v1/jobs/{jid}/export", params={"format": "json"})
        c_ec, ec, _ = client.request("GET", f"/api/v1/jobs/{jid}/export", params={"format": "csv"})
        assert c_ej == 200 and len(ej["distribution"]) >= 1
        assert c_ec == 200 and jid in ec
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_workspace_quick_benchmark_and_ascii_qasm_invariants(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv7_qbench.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        # 1. Verify ZERO Unicode arrows in all seeded templates and compiled OpenQASM
        code, listed, _ = client.request("GET", "/api/v1/workspaces/circuits")
        assert code == 200 and listed["total"] == 4
        for c in listed["circuits"]:
            assert "\u2192" not in c["qasm"], f"Unicode arrow in seeded circuit '{c['name']}'"
            assert "->" in c["qasm"], f"Expected ASCII '->' measurement syntax in '{c['name']}'"
            c_i, insp, _ = client.request(
                "POST",
                "/api/v1/compiler/inspect",
                {"qasm": c["qasm"], "backend_id": c["backend_id"], "opt_level": 3, "enable_zx": True},
            )
            assert c_i == 200
            assert "\u2192" not in insp["compiled_qasm"]
            assert "\u2192" not in insp["compiled_qasm2"]

        # Reject Unicode arrow injected into QASM input (HTTP 400)
        bad_arrow_qasm = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\ncreg c[2];\nh q[0];\nmeasure q[0] \u2192 c[0];'
        c_ba1, _, _ = client.request("POST", "/api/v1/compiler/inspect", {"qasm": bad_arrow_qasm})
        c_ba2, _, _ = client.request(
            "POST",
            "/api/v1/workspaces/circuits",
            {"name": "Unicode Arrow Probe", "qasm": bad_arrow_qasm},
        )
        assert c_ba1 == 400 and c_ba2 == 400

        # 2. Empty DB starts with 0 jobs; quick-benchmark creates 2 completed jobs & populates compile cache hits
        code, before_jobs, _ = client.request("GET", "/api/v1/jobs")
        assert code == 200 and len(before_jobs["jobs"]) == 0

        code, qb, _ = client.request("POST", "/api/v1/workspaces/quick-benchmark")
        assert code == 201
        assert qb["backend_id"] == "wukong_12q_grid"
        assert qb["jobs_created"] == 2
        assert len(qb["jobs"]) == 2
        assert all(j["status"] == "COMPLETED" for j in qb["jobs"])
        assert qb["cache_metrics"]["cache_hits"] >= 1
        assert qb["cache_metrics"]["cache_hit_rate"] > 0.0
        assert qb["storage_metrics"]["total_jobs"] == 2

        # Explicit backend override
        code, qb2, _ = client.request(
            "POST",
            "/api/v1/workspaces/quick-benchmark",
            json_body={"backend_id": "heron_12q_heavyhex", "shots": 256, "opt_level": 2},
        )
        assert code == 201 and qb2["backend_id"] == "heron_12q_heavyhex" and qb2["shots"] == 256
        assert qb2["storage_metrics"]["total_jobs"] == 4

        # Unknown backend -> 404
        c_404, _, _ = client.request(
            "POST",
            "/api/v1/workspaces/quick-benchmark",
            json_body={"backend_id": "missing_qpu"},
        )
        assert c_404 == 404
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()

    # RBAC check when require_auth=True
    app_auth = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv7_qbench_auth.db').as_posix()}",
        require_auth=True,
        start_worker=False,
    )
    client_auth = InProcessCloudV7Client(app_auth)
    try:
        c_401, _, _ = client_auth.request("POST", "/api/v1/workspaces/quick-benchmark")
        assert c_401 == 401
    finally:
        app_auth.state.jobs.shutdown()
        app_auth.state.repo.close()


def test_version_8_0_0_parity(tmp_path: Path) -> None:
    assert quantumvista.__version__ == "9.0.0"
    doc = run_doctor_check()
    assert "v9.0.0" in doc["platform"]
    assert doc["healthy"] is True

    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv8_ver.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        schema = app.openapi()
        assert schema["info"]["version"] == "9.0.0"
        assert "v9.0" in schema["info"]["title"]

        c1, h, _ = client.request("GET", "/api/v1/health")
        c2, m, _ = client.request("GET", "/api/v1/cloud/metrics")
        assert c1 == 200 and h["version"] == "9.0.0" and h["pure_software_mode"] is True
        assert c2 == 200 and m["version"] == "9.0.0" and m["pure_software_mode"] is True
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()
