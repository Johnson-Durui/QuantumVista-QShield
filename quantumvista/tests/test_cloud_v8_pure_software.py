"""QuantumVista Studio v8.0 Pure-Software Production API Test Suite.

Zero-socket in-process FastAPI testing (no TestClient/socketpair hangs on Windows) covering:
  1. POST /api/v1/simulator/compare-noise — 3-way Ideal vs Custom Kraus DM vs Gate-Folding ZNE
  2. POST /api/v1/compiler/convert — OpenQASM 3.0 / Qiskit / Cirq / PennyLane conversion + exact fidelity
  3. POST /api/v1/solvers/business/portfolio — real CSV & JSON Markowitz QUBO/QAOA + efficient frontier + CSV export
  4. POST /api/v1/solvers/business/routing — real CSV & JSON 2D VRP CVaR-QAOA + SVG geometry + greedy comparison
  5. POST /api/v1/solvers/business/maxcut — real CSV & JSON Weighted MaxCut QAOA + bipartite partition
  6. GET /api/v1/solvers/catalog — 4 pure-compute domains (47 solvers) default + ?include_legacy=true (50 solvers)
  7. Pure-software standalone readiness (`doctor`, `simulator_fabric`, standalone `qcontrol_bridge`)
  8. Strict RFC-8259 JSON (no NaN/Inf), ASCII-only QASM arrows, validation (400/422), and RBAC (401)
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

import pytest

import quantumvista
from quantumvista.cli import run_doctor_check
from quantumvista.cloud_api.app import create_cloud_app
from quantumvista.hardware import qcontrol_bridge
from tests.test_cloud_v7_enterprise_apis import InProcessCloudV7Client


def _assert_rfc8259_json(payload: Any) -> None:
    dumped = json.dumps(payload, allow_nan=False, ensure_ascii=False)
    assert dumped and "NaN" not in dumped and "Infinity" not in dumped


GHZ_4Q_QASM = (
    'OPENQASM 2.0;\ninclude "qelib1.inc";\n'
    "qreg q[4];\ncreg c[4];\n"
    "h q[0];\ncx q[0],q[1];\ncx q[1],q[2];\ncx q[2],q[3];\n"
    "measure q[0] -> c[0];\nmeasure q[1] -> c[1];\n"
    "measure q[2] -> c[2];\nmeasure q[3] -> c[3];"
)


def test_v8_simulator_compare_noise_and_zne_validation(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv8_noise.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        code, res, _ = client.request(
            "POST",
            "/api/v1/simulator/compare-noise",
            json_body={
                "qasm": GHZ_4Q_QASM,
                "shots": 1024,
                "t1_us": 95.0,
                "t2_us": 65.0,
                "gate_1q_error": 0.001,
                "gate_2q_error": 0.018,
                "readout_error": 0.012,
                "enable_zne": True,
            },
        )
        assert code == 200
        _assert_rfc8259_json(res)
        assert res["num_qubits"] == 4
        assert res["num_gates"] == 4
        assert res["enable_zne"] is True
        assert abs(sum(res["ideal_probabilities"].values()) - 1.0) < 1e-4
        assert abs(sum(res["noisy_probabilities"].values()) - 1.0) < 1e-4
        assert abs(sum(res["zne_probabilities"].values()) - 1.0) < 1e-4
        assert len(res["comparison_bars"]) >= 2
        assert len(res["fold_curve"]) == 3
        assert [pt["scale_factor"] for pt in res["fold_curve"]] == [1, 3, 5]

        m = res["metrics"]
        assert 0.0 <= m["noisy_tvd"] <= 1.0
        assert 0.0 <= m["zne_tvd"] <= 1.0
        assert m["zne_tvd"] <= m["noisy_tvd"] + 1e-6
        assert m["zne_error_reduction_factor"] >= 1.0
        assert 0.0 < m["noisy_purity"] <= 1.0001
        assert 0.0 <= m["noisy_state_fidelity"] <= 1.0001

        # enable_zne=False returns single scale_factor=1 curve
        code_no_zne, res_no_zne, _ = client.request(
            "POST",
            "/api/v1/simulator/compare-noise",
            json_body={"qasm": GHZ_4Q_QASM, "enable_zne": False},
        )
        assert code_no_zne == 200
        assert res_no_zne["enable_zne"] is False
        assert len(res_no_zne["fold_curve"]) == 1
        assert res_no_zne["metrics"]["zne_error_reduction_factor"] == 1.0

        # T2 > 2*T1 physical clamping still succeeds cleanly
        code_clamp, res_clamp, _ = client.request(
            "POST",
            "/api/v1/simulator/compare-noise",
            json_body={"qasm": GHZ_4Q_QASM, "t1_us": 50.0, "t2_us": 200.0},
        )
        assert code_clamp == 200
        assert res_clamp["noise_model"]["effective_t2_us"] <= 100.0

        # >8 qubits rejected cleanly with HTTP 400
        q9 = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[9];\nh q[0];'
        c_q9, _, _ = client.request("POST", "/api/v1/simulator/compare-noise", json_body={"qasm": q9})
        assert c_q9 == 400

        # Unicode arrow rejected cleanly with HTTP 400
        bad_arrow = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\ncreg c[2];\nh q[0];\nmeasure q[0] \u2192 c[0];'
        c_arrow, _, _ = client.request("POST", "/api/v1/simulator/compare-noise", json_body={"qasm": bad_arrow})
        assert c_arrow == 400

        # Malformed QASM rejected with HTTP 400
        c_bad, _, _ = client.request("POST", "/api/v1/simulator/compare-noise", json_body={"qasm": "NOT_A_CIRCUIT_AT_ALL;"})
        assert c_bad == 400
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_v8_multi_framework_converter_all_targets_and_validation(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv8_conv.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        param_qasm = (
            'OPENQASM 2.0;\ninclude "qelib1.inc";\n'
            "qreg q[3];\ncreg c[3];\n"
            "h q[0];\nry(0.625) q[1];\ncx q[0],q[1];\nrz(1.25) q[1];\ncx q[1],q[2];\n"
            "measure q[0] -> c[0];\nmeasure q[1] -> c[1];\nmeasure q[2] -> c[2];"
        )
        expected_snippets = {
            "openqasm3": ("openqasm3", "OPENQASM 3.0;"),
            "qiskit": ("python", "from qiskit import QuantumCircuit"),
            "cirq": ("python", "import cirq"),
            "pennylane": ("python", "import pennylane as qml"),
        }

        for fmt, (lang, snippet) in expected_snippets.items():
            code, res, _ = client.request(
                "POST",
                "/api/v1/compiler/convert",
                json_body={"source_qasm": param_qasm, "target_format": fmt},
            )
            assert code == 200, f"convert to {fmt} failed: {res}"
            _assert_rfc8259_json(res)
            assert res["target_format"] == fmt
            assert res["language"] == lang
            assert snippet in res["code"]
            assert "\u2192" not in res["code"]
            assert res["num_qubits"] == 3
            assert res["gate_count"] == 5
            assert res["two_qubit_gates"] == 2
            assert res["verified_equivalent"] is True
            assert res["equivalence_fidelity"] > 0.999999
            if fmt != "openqasm3":
                assert isinstance(res["ir_json"], dict)

        # `qasm` alias works as well as `source_qasm`
        c_alias, r_alias, _ = client.request(
            "POST",
            "/api/v1/compiler/convert",
            json_body={"qasm": GHZ_4Q_QASM, "target_format": "qiskit"},
        )
        assert c_alias == 200 and r_alias["verified_equivalent"] is True

        # OpenQASM 3.0 input converts cleanly to PennyLane
        qasm3_in = (
            'OPENQASM 3.0;\ninclude "stdgates.inc";\n'
            "qubit[2] q;\nbit[2] c;\nh q[0];\ncx q[0], q[1];\nc[0] = measure q[0];\n"
        )
        c_q3, r_q3, _ = client.request(
            "POST",
            "/api/v1/compiler/convert",
            json_body={"source_qasm": qasm3_in, "target_format": "pennylane"},
        )
        assert c_q3 == 200 and r_q3["source_format"] == "openqasm3" and r_q3["verified_equivalent"] is True

        # Missing both source_qasm & qasm -> 400; invalid target_format -> 422
        c_missing, _, _ = client.request("POST", "/api/v1/compiler/convert", json_body={"target_format": "qiskit"})
        assert c_missing == 400
        c_bad_fmt, _, _ = client.request(
            "POST",
            "/api/v1/compiler/convert",
            json_body={"source_qasm": GHZ_4Q_QASM, "target_format": "braket"},
        )
        assert c_bad_fmt == 422
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_v8_business_portfolio_csv_json_and_validation(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv8_port.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        csv_text = (
            "symbol,expected_return,volatility\n"
            "AAPL,0.16,0.22\n"
            "NVDA,0.24,0.36\n"
            "MSFT,0.14,0.19\n"
            "JNJ,0.08,0.13\n"
            "TLT,0.04,0.09\n"
        )
        code, res, _ = client.request(
            "POST",
            "/api/v1/solvers/business/portfolio",
            json_body={"csv_text": csv_text, "budget_k": 3, "risk_aversion": 0.6, "qaoa_layers": 2},
        )
        assert code == 200
        _assert_rfc8259_json(res)
        assert res["num_assets"] == 5
        assert res["budget_k"] == 3
        assert len(res["selected_portfolio"]["symbols"]) == 3
        assert abs(sum(res["selected_portfolio"]["weights"].values()) - 1.0) < 1e-4
        assert len(res["efficient_frontier"]) >= 3
        assert res["exact_optimum"]["qubo_objective"] <= res["selected_portfolio"]["qubo_objective"] + 1e-6

        # Validate downloadable csv_export
        rows = list(csv.reader(io.StringIO(res["csv_export"])))
        assert rows[0] == ["symbol", "expected_return", "volatility", "selected", "weight"]
        assert len(rows) == 6

        # Headerless CSV also parses cleanly
        no_hdr_csv = "AAA,0.12,0.20\nBBB,0.18,0.25\nCCC,0.09,0.11\nDDD,0.15,0.22\n"
        c_nh, r_nh, _ = client.request(
            "POST",
            "/api/v1/solvers/business/portfolio",
            json_body={"csv_text": no_hdr_csv, "budget_k": 2},
        )
        assert c_nh == 200 and r_nh["num_assets"] == 4 and len(r_nh["selected_portfolio"]["symbols"]) == 2

        # JSON assets + explicit correlation matrix
        json_assets = [
            {"symbol": "A", "expected_return": 0.12, "volatility": 0.18},
            {"symbol": "B", "expected_return": 0.15, "volatility": 0.24},
            {"symbol": "C", "expected_return": 0.07, "volatility": 0.10},
        ]
        corr = [[1.0, 0.35, -0.15], [0.35, 1.0, 0.05], [-0.15, 0.05, 1.0]]
        c_js, r_js, _ = client.request(
            "POST",
            "/api/v1/solvers/business/portfolio",
            json_body={"assets": json_assets, "correlations": corr, "budget_k": 2},
        )
        assert c_js == 200 and len(r_js["selected_portfolio"]["symbols"]) == 2

        # Validation error cases -> HTTP 400
        bad_payloads = [
            {"csv_text": "symbol,expected_return,volatility\nONLYONE,0.1,0.2\n", "budget_k": 1},
            {"csv_text": "symbol,expected_return,volatility\nA,0.1,-0.2\nB,0.2,0.1\n", "budget_k": 1},
            {"csv_text": "symbol,expected_return,volatility\nA,0.1,0.2\nA,0.2,0.1\n", "budget_k": 1},
            {"csv_text": "symbol,expected_return,volatility\nA,0.1,0.2\nB,0.2,0.1\n", "budget_k": 5},
            {"csv_text": "symbol,expected_return,volatility\nA,abc,0.2\nB,0.2,0.1\n", "budget_k": 1},
            {"assets": json_assets, "correlations": [[1.0, 0.2], [0.2, 1.0]], "budget_k": 2},
        ]
        for bp in bad_payloads:
            c_err, _, _ = client.request("POST", "/api/v1/solvers/business/portfolio", json_body=bp)
            assert c_err == 400, f"Expected 400 for {bp}, got {c_err}"
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_v8_business_routing_csv_json_and_validation(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv8_vrp.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        csv_text = (
            "id,x,y,demand\n"
            "DEPOT,0,0,0\n"
            "S1,2,4,3\n"
            "S2,5,3,2\n"
            "S3,4,-3,4\n"
            "S4,-3,-2,2\n"
            "S5,-2,3,1\n"
        )
        code, res, _ = client.request(
            "POST",
            "/api/v1/solvers/business/routing",
            json_body={"csv_text": csv_text, "num_vehicles": 2, "cvar_alpha": 0.25},
        )
        assert code == 200
        _assert_rfc8259_json(res)
        assert res["depot"]["id"] == "DEPOT"
        assert res["num_stops"] == 6
        assert res["num_vehicles"] == 2
        assert len(res["routes"]) == 2
        for route in res["routes"]:
            assert route["stop_ids"][0] == "DEPOT" and route["stop_ids"][-1] == "DEPOT"
            assert len(route["coordinates"]) == len(route["stop_ids"])
        assert res["total_distance"] <= res["greedy_baseline_distance"] + 1e-6
        assert res["bounds"]["min_x"] <= 0.0 <= res["bounds"]["max_x"]

        # JSON stops with 1 vehicle (TSP) & 3 vehicles
        stops_json = [
            {"id": "D0", "x": 0.0, "y": 0.0, "demand": 0.0},
            {"id": "C1", "x": 1.0, "y": 3.0, "demand": 2.0},
            {"id": "C2", "x": 4.0, "y": 2.0, "demand": 1.0},
            {"id": "C3", "x": -2.0, "y": -3.0, "demand": 3.0},
            {"id": "C4", "x": -3.0, "y": 2.0, "demand": 2.0},
        ]
        for nv in (1, 3):
            c_nv, r_nv, _ = client.request(
                "POST",
                "/api/v1/solvers/business/routing",
                json_body={"stops": stops_json, "num_vehicles": nv},
            )
            assert c_nv == 200 and r_nv["num_vehicles"] == nv and len(r_nv["routes"]) == nv

        # Validation error cases -> HTTP 400
        bad_payloads = [
            {"csv_text": "id,x,y\nD0,0,0\nS1,1,1\n", "num_vehicles": 1},
            {"csv_text": "id,x,y,demand\nD0,0,0,0\nS1,1,1,-2\nS2,2,2,1\n", "num_vehicles": 1},
            {"csv_text": "id,x,y\nD0,0,0\nS1,1,1\nS1,2,2\n", "num_vehicles": 1},
            {"csv_text": "id,x,y\nD0,bad,0\nS1,1,1\nS2,2,2\n", "num_vehicles": 1},
        ]
        for bp in bad_payloads:
            c_err, _, _ = client.request("POST", "/api/v1/solvers/business/routing", json_body=bp)
            assert c_err == 400, f"Expected 400 for {bp}, got {c_err}"
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_v8_business_maxcut_csv_json_and_validation(tmp_path: Path) -> None:
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv8_mc.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        csv_text = (
            "u,v,weight\n"
            "A,B,2.0\n"
            "B,C,3.0\n"
            "C,D,2.5\n"
            "D,E,1.5\n"
            "E,A,2.0\n"
            "A,C,1.0\n"
        )
        code, res, _ = client.request(
            "POST",
            "/api/v1/solvers/business/maxcut",
            json_body={"csv_text": csv_text, "depths": [1, 2], "seed": 2026},
        )
        assert code == 200
        _assert_rfc8259_json(res)
        assert res["num_nodes"] == 5
        assert res["num_edges"] == 6
        assert len(res["set_a"]) >= 1 and len(res["set_b"]) >= 1
        assert len(res["set_a"]) + len(res["set_b"]) == 5
        assert res["approximation_ratio"] >= 0.70
        assert res["qaoa_cut_value"] <= res["exact_max_cut"] + 1e-6

        cut_from_edges = sum(e["weight"] for e in res["edges"] if e["is_cut"])
        assert abs(cut_from_edges - res["qaoa_cut_value"]) < 1e-4
        assert len(res["depth_progression"]) == 2

        # JSON edges with integer node IDs
        edges_json = [
            {"u": 0, "v": 1, "weight": 4.0},
            {"u": 1, "v": 2, "weight": 3.0},
            {"u": 2, "v": 3, "weight": 4.0},
            {"u": 3, "v": 0, "weight": 3.0},
        ]
        c_js, r_js, _ = client.request(
            "POST",
            "/api/v1/solvers/business/maxcut",
            json_body={"edges": edges_json, "depths": [1, 2]},
        )
        assert c_js == 200 and abs(r_js["exact_max_cut"] - 14.0) < 1e-6

        # Validation error cases -> HTTP 400
        bad_payloads = [
            {"csv_text": "u,v,weight\nA,A,1.0\n"},
            {"csv_text": "u,v,weight\nA,B,-1.0\n"},
            {"csv_text": "u,v,weight\nA,B,nan\n"},
            {"edges": []},
            {"edges": [{"u": "X", "v": "X", "weight": 1.0}]},
        ]
        for bp in bad_payloads:
            c_err, _, _ = client.request("POST", "/api/v1/solvers/business/maxcut", json_body=bp)
            assert c_err == 400, f"Expected 400 for {bp}, got {c_err}"
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()


def test_v8_pure_compute_catalog_doctor_standalone_bridge_and_rbac(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert quantumvista.__version__ == "9.0.0"

    # CLI doctor must be healthy in pure-software mode
    cli_doc = run_doctor_check()
    assert cli_doc["healthy"] is True
    assert cli_doc["pure_software_mode"] is True
    assert "QuantumVista Studio v9.0.0" in cli_doc["platform"]
    assert len(cli_doc["simulator_engines"]) == 5

    # Standalone qcontrol_bridge works cleanly with zero QControlOS installed
    monkeypatch.setattr(qcontrol_bridge, "_try_import_qcontrolos", lambda: None)
    assert qcontrol_bridge.is_qcontrolos_bridge_available() is False
    st_br = qcontrol_bridge.dispatch_circuit_to_qcontrolos(shots=128, seed=2026)
    assert st_br["bridge_mode"] == "standalone_emulated_pulse_twin"
    assert st_br["qcontrolos_native_connected"] is False
    assert st_br["safety_gate"]["all_passed"] is True
    assert st_br["safety_gate"]["passed_count"] == 6
    assert len(st_br["qcontrolos_hil_vm"]["dac_i_preview"]) > 10
    assert len(st_br["waveform_preview"]["time_ns"]) > 10
    assert sum(st_br["hil_shot_counts"].values()) == 128

    # Default catalog -> 4 pure-compute domains / 47 solvers; include_legacy=true -> 5 domains / 50 solvers
    app = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv8_cat.db').as_posix()}",
        require_auth=False,
        start_worker=False,
    )
    client = InProcessCloudV7Client(app)
    try:
        c_def, cat_def, _ = client.request("GET", "/api/v1/solvers/catalog")
        assert c_def == 200
        assert cat_def["include_legacy"] is False
        assert cat_def["total_solvers"] == 47
        assert cat_def["filtered_count"] == 47
        assert {d["id"] for d in cat_def["domains"]} == {"chemistry", "optimization", "many_body", "mitigation"}
        assert all(s["domain"] != "security" for s in cat_def["solvers"])

        c_leg, cat_leg, _ = client.request("GET", "/api/v1/solvers/catalog", params={"include_legacy": True})
        assert c_leg == 200
        assert cat_leg["include_legacy"] is True
        assert cat_leg["total_solvers"] == 53
        assert len(cat_leg["domains"]) == 5

        c_sec, cat_sec, _ = client.request("GET", "/api/v1/solvers/catalog", params={"domain": "security"})
        assert c_sec == 200 and cat_sec["filtered_count"] == 6

        # System doctor includes simulator_fabric (5 backends) and pure_software_mode=True
        c_doc, doc, _ = client.request("GET", "/api/v1/system/doctor")
        assert c_doc == 200
        assert doc["healthy"] is True
        assert doc["version"] == "9.0.0"
        assert doc["pure_software_mode"] is True
        fab = doc["simulator_fabric"]
        assert fab["pure_software_ready"] is True
        assert fab["engines_loaded"] == 26 and fab["engines_total"] == 26
        assert len(fab["backends"]) == 5
        assert all(b["ready"] is True for b in fab["backends"])
    finally:
        app.state.jobs.shutdown()
        app.state.repo.close()

    # RBAC 401 enforcement on all 5 new v8.0 POST endpoints
    app_auth = create_cloud_app(
        database_url=f"sqlite:///{(tmp_path / 'qv8_rbac.db').as_posix()}",
        require_auth=True,
        start_worker=False,
    )
    client_auth = InProcessCloudV7Client(app_auth)
    try:
        for path, body in (
            ("/api/v1/simulator/compare-noise", {"qasm": GHZ_4Q_QASM}),
            ("/api/v1/compiler/convert", {"source_qasm": GHZ_4Q_QASM, "target_format": "qiskit"}),
            ("/api/v1/solvers/business/portfolio", {"csv_text": "symbol,expected_return,volatility\nA,0.1,0.2\nB,0.2,0.3\n", "budget_k": 1}),
            ("/api/v1/solvers/business/routing", {"csv_text": "id,x,y\nD,0,0\nA,1,1\nB,2,2\n", "num_vehicles": 1}),
            ("/api/v1/solvers/business/maxcut", {"csv_text": "u,v,weight\nA,B,1\nB,C,2\n"}),
        ):
            c_unauth, _, _ = client_auth.request("POST", path, json_body=body)
            assert c_unauth == 401, f"Expected 401 on {path} without API key, got {c_unauth}"
    finally:
        app_auth.state.jobs.shutdown()
        app_auth.state.repo.close()
