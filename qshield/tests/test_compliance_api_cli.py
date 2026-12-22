"""Tests for Overview, Doctor, Compliance (Mosca HNDL), Benchmarks, Metrics, OpenAPI & CLI."""

from __future__ import annotations

import json
from pathlib import Path

from qshield.cli import main as cli_main
from tests.conftest import InProcessASGIClient, PROJECT_ROOT


def test_health_overview_doctor_and_metrics(client: InProcessASGIClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    hdata = health.json()
    assert hdata["status"] == "ok"
    assert hdata["version"] == "2.0.0"
    assert hdata["engines_total"] == 7

    overview = client.get("/api/v1/overview/summary")
    assert overview.status_code == 200
    odata = overview.json()
    assert odata["version"] == "2.0.0"
    assert odata["managed_keys_total"] == 4
    assert odata["active_certs_count"] == 3
    assert odata["audit_chain"]["valid"] is True
    assert len(odata["algorithm_distribution"]) == 4
    assert len(odata["compliance_progress"]) == 3
    assert len(odata["recent_events"]) >= 4

    doctor = client.get("/api/v1/system/doctor")
    assert doctor.status_code == 200
    ddata = doctor.json()
    assert ddata["version"] == "2.0.0"
    assert len(ddata["native_core"]["engines"]) == 7
    assert len(ddata["kat_self_tests"]) == 10
    assert ddata["audit_chain"]["valid"] is True
    assert ddata["database"]["connected"] is True

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "qshield_keys_total" in metrics.text
    assert "qshield_audit_chain_valid 1" in metrics.text

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    assert openapi.json()["info"]["version"] == "2.0.0"


def test_compliance_mosca_inequality_scenarios(client: InProcessASGIClient) -> None:
    # Critical HNDL: X(15) + Y(4) = 19 > Z(10)
    r_crit = client.post(
        "/api/v1/compliance/assess",
        json={"data_shelf_life_years": 15.0, "migration_years": 4.0, "crqc_horizon_years": 10.0},
    )
    assert r_crit.status_code == 200
    c = r_crit.json()
    assert c["mosca"]["hndl_at_risk"] is True
    assert c["mosca"]["urgency_level"] == "CRITICAL"
    assert c["mosca"]["x_plus_y"] == 19.0
    assert len(c["frameworks"]) == 3
    assert len(c["threat_matrix"]) >= 8
    assert len(c["roadmap"]) >= 4

    # Controlled window: X(2) + Y(1) = 3 < Z(15)
    r_ctrl = client.post(
        "/api/v1/compliance/assess",
        json={"data_shelf_life_years": 2.0, "migration_years": 1.0, "crqc_horizon_years": 15.0},
    )
    assert r_ctrl.status_code == 200
    ctrl = r_ctrl.json()
    assert ctrl["mosca"]["hndl_at_risk"] is False
    assert ctrl["mosca"]["urgency_level"] == "CONTROLLED"


def test_benchmark_suite_endpoint(client: InProcessASGIClient) -> None:
    resp = client.post("/api/v1/benchmarks/pqc-suite", json={"iterations": 20, "include_slh_dsa": True})
    assert resp.status_code == 200
    data = resp.json()
    assert data["engine_version"] == "2.0.0"
    algos = {r["algorithm"] for r in data["results"]}
    assert {"ML-KEM-512", "ML-KEM-768", "ML-KEM-1024", "ML-DSA-44", "ML-DSA-65", "ML-DSA-87"}.issubset(algos)
    assert len(data["classical_baseline"]) == 3


def test_cli_scan_and_demo_commands(tmp_path: Path, monkeypatch: object) -> None:
    db_file = tmp_path / "cli_test.db"
    monkeypatch.setenv("QSHIELD_DB_URL", f"sqlite:///{db_file.as_posix()}")  # type: ignore[attr-defined]
    cbom_out = tmp_path / "out_cbom.json"

    rc_scan = cli_main(["scan", str(PROJECT_ROOT / "examples"), "--out", str(cbom_out)])
    assert rc_scan == 0
    assert cbom_out.exists()
    cbom_obj = json.loads(cbom_out.read_text(encoding="utf-8"))
    assert cbom_obj["bomFormat"] == "CycloneDX"
    assert cbom_obj["specVersion"] == "1.6"

    rc_demo = cli_main(["demo"])
    assert rc_demo == 0
