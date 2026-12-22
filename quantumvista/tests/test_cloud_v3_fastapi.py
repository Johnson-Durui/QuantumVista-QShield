"""
QuantumVista Cloud v3.0 端到端集成测试：
覆盖 FastAPI 云网关、多租户 API Key 鉴权与限流、SHA-256 编译缓存命中、
OpenQASM 3.0 实时经典前馈隐形传态、Qiskit JSON IR 双向互转、SQLAlchemy ORM 与 WebSocket 推送。
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from quantumvista.cloud_api import create_cloud_app
from quantumvista.interop import TELEPORTATION_QASM3_DEMO


def test_cloud_v3_health_metrics_and_compile_cache():
    app = create_cloud_app(database_url="sqlite:///:memory:", redis_url=None, require_auth=False, start_worker=False)
    with TestClient(app) as client:
        r_health = client.get("/api/v1/health")
        assert r_health.status_code == 200
        body = r_health.json()
        assert body["version"] == "3.0.0"
        assert body["storage_metrics"]["db_driver"] == "sqlite"
        assert "X-Request-ID" in r_health.headers
        assert "X-Process-Time-Ms" in r_health.headers

        # 第一次编译应为 cache miss，第二次完全相同请求必须命中缓存
        payload = {
            "backend_id": "wukong_12q_grid",
            "opt_level": 3,
            "compare_all_levels": True,
            "qasm": 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[3];\nh q[0];\ncx q[0],q[2];',
        }
        r1 = client.post("/api/v1/compile", json=payload)
        assert r1.status_code == 200
        assert r1.json()["cache_hit"] is False

        r2 = client.post("/api/v1/compile", json=payload)
        assert r2.status_code == 200
        assert r2.json()["cache_hit"] is True

        r_prom = client.get("/metrics")
        assert r_prom.status_code == 200
        assert "qv_compile_cache_hit_rate 0.5" in r_prom.text


def test_multitenant_auth_and_rbac():
    app = create_cloud_app(database_url="sqlite:///:memory:", redis_url=None, require_auth=True, start_worker=False)
    with TestClient(app) as client:
        # 强制鉴权模式下，无 Key 或错 Key 返回 401
        assert client.get("/api/v1/auth/keys").status_code == 401
        assert client.get("/api/v1/auth/keys", headers={"X-API-Key": "invalid-key"}).status_code == 401

        admin_hdr = {"X-API-Key": "qv-demo-key-2026"}
        r_create = client.post(
            "/api/v1/auth/keys",
            headers=admin_hdr,
            json={"tenant_id": "guodun-lab", "role": "researcher", "rate_limit_rpm": 60},
        )
        assert r_create.status_code == 201
        researcher_key = r_create.json()["api_key"]

        # researcher Key 可以正常提交查询，但无权签发新 Key (403)
        r_list = client.get("/api/v1/auth/keys", headers={"X-API-Key": researcher_key})
        assert r_list.status_code == 200
        assert r_list.json()["current_tenant"] == "guodun-lab"

        r_forbid = client.post(
            "/api/v1/auth/keys",
            headers={"X-API-Key": researcher_key},
            json={"tenant_id": "unauthorized-tenant", "role": "admin"},
        )
        assert r_forbid.status_code == 403


def test_openqasm3_dynamic_teleportation_and_qiskit_interop():
    app = create_cloud_app(database_url="sqlite:///:memory:", redis_url=None, require_auth=False, start_worker=False)
    with TestClient(app) as client:
        r_sim = client.post(
            "/api/v1/qasm3/simulate",
            json={"qasm3": TELEPORTATION_QASM3_DEMO, "shots": 2048, "seed": 123},
        )
        assert r_sim.status_code == 200
        data = r_sim.json()
        assert data["has_dynamic_feedforward"] is True
        assert data["branch_trigger_rate"] > 0.5
        # 统计目标比特 c[2] (最高位 bitstring[0]) 为 1 的总概率，理论值为 sin^2(pi/6) = 0.25
        p_target_1 = sum(prob for bstr, prob in data["probabilities"].items() if bstr[0] == "1")
        assert abs(p_target_1 - 0.25) < 0.035

        # 测试 OpenQASM 2.0 -> Qiskit JSON -> OpenQASM 3.0 往返转换
        qasm2 = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0],q[1];'
        r_qiskit = client.post(
            "/api/v1/interop/convert",
            json={"source_format": "openqasm2", "target_format": "qiskit_json", "content": qasm2},
        )
        assert r_qiskit.status_code == 200
        qiskit_ir = r_qiskit.json()["output"]
        assert qiskit_ir["schema"] == "quantumvista.qiskit-ir.v1"
        assert qiskit_ir["num_qubits"] == 2

        r_q3 = client.post(
            "/api/v1/interop/convert",
            json={"source_format": "qiskit_json", "target_format": "openqasm3", "content": qiskit_ir},
        )
        assert r_q3.status_code == 200
        assert "OPENQASM 3.0;" in r_q3.json()["output"]


def test_sqlalchemy_job_persistence_and_websocket_stream():
    app = create_cloud_app(database_url="sqlite:///:memory:", redis_url=None, require_auth=False, start_worker=False)
    with TestClient(app) as client:
        r_job = client.post(
            "/api/v1/jobs",
            json={
                "job_type": "STABILIZER_GHZ",
                "job_name": "cloud_100q_test",
                "backend_id": "wukong_12q_grid",
                "priority": 9,
                "shots": 128,
                "run_sync": True,
                "payload": {"num_qubits": 100},
            },
        )
        assert r_job.status_code == 201
        job = r_job.json()["job"]
        assert job["status"] == "COMPLETED"
        assert job["result"]["num_qubits"] == 100

        with client.websocket_connect("/ws/jobs") as ws:
            snap = ws.receive_json()
            assert snap["event"] == "snapshot"
            assert len(snap["jobs"]) >= 1
            ws.send_text("ping")
            pong = ws.receive_json()
            assert pong["event"] == "pong"
