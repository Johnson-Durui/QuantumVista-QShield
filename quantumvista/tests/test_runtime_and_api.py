"""
端到端集成测试：SQLite WAL 存储引擎、异步优先级任务工作线程队列与全套 /api/v1/* 企业级 REST 接口
"""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from quantumvista.server import QuantumVistaPlatformApp


class TestRuntimeAndRESTAPI(unittest.TestCase):
    def test_full_rest_api_and_async_sqlite_job_queue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_file = Path(tmp_dir) / "test_qv_enterprise.db"
            app = QuantumVistaPlatformApp(db_path=db_file, start_worker=True)
            try:
                # 1. Health & Fleet Discovery
                code, health = app.handle_api("GET", "/api/v1/health")
                self.assertEqual(code, 200)
                self.assertEqual(health["version"], "2.0.0")
                self.assertIn("wukong_12q_grid", health["registered_backends"])

                code, fleet = app.handle_api("GET", "/api/v1/backends")
                self.assertEqual(code, 200)
                self.assertEqual(len(fleet["backends"]), 3)

                # 2. Automated Chip Calibration & Persistence
                code, cal_resp = app.handle_api(
                    "POST",
                    "/api/v1/calibrate",
                    body={"backend_id": "wukong_12q_grid", "qubit_id": 5},
                )
                self.assertEqual(code, 200)
                self.assertGreater(cal_resp["calibration"]["rb_fidelity"], 0.995)

                code, cal_list = app.handle_api("GET", "/api/v1/calibrations", query={"backend_id": ["wukong_12q_grid"]})
                self.assertEqual(code, 200)
                self.assertEqual(len(cal_list["calibrations"]), 1)

                # 3. Multi-Level O0..O3 Compiler Matrix API
                code, comp = app.handle_api(
                    "POST",
                    "/api/v1/compile",
                    body={
                        "backend_id": "wukong_12q_grid",
                        "opt_level": 3,
                        "compare_all_levels": True,
                        "qasm": 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\nh q[0];\ncx q[0],q[3];\ncx q[1],q[2];',
                    },
                )
                self.assertEqual(code, 200)
                self.assertEqual(len(comp["level_comparison"]), 4)
                self.assertGreater(
                    comp["level_comparison"][3]["estimated_fidelity"],
                    comp["level_comparison"][0]["estimated_fidelity"],
                )

                # 4. Async Background Worker Queue (CIRCUIT_QASM + STABILIZER_GHZ 100Q)
                code, j1 = app.handle_api(
                    "POST",
                    "/api/v1/jobs",
                    body={
                        "job_type": "CIRCUIT_QASM",
                        "job_name": "bell_mitigated_run",
                        "backend_id": "heron_12q_heavyhex",
                        "priority": 9,
                        "opt_level": 3,
                        "shots": 512,
                        "mitigate_readout": True,
                        "payload": {"qasm": 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0],q[1];'},
                    },
                )
                self.assertEqual(code, 201)
                jid1 = j1["job"]["job_id"]

                code, j2 = app.handle_api(
                    "POST",
                    "/api/v1/jobs",
                    body={
                        "job_type": "STABILIZER_GHZ",
                        "job_name": "cat_120q",
                        "priority": 8,
                        "shots": 128,
                        "payload": {"num_qubits": 120},
                    },
                )
                self.assertEqual(code, 201)
                jid2 = j2["job"]["job_id"]

                # 等待后台异步线程消费完成
                deadline = time.time() + 4.0
                while time.time() < deadline:
                    _, s1 = app.handle_api("GET", f"/api/v1/jobs/{jid1}")
                    _, s2 = app.handle_api("GET", f"/api/v1/jobs/{jid2}")
                    if s1["job"]["status"] == "COMPLETED" and s2["job"]["status"] == "COMPLETED":
                        break
                    time.sleep(0.05)

                _, final_j1 = app.handle_api("GET", f"/api/v1/jobs/{jid1}")
                _, final_j2 = app.handle_api("GET", f"/api/v1/jobs/{jid2}")
                self.assertEqual(final_j1["job"]["status"], "COMPLETED")
                self.assertEqual(final_j2["job"]["status"], "COMPLETED")
                mit_probs = final_j1["job"]["result"]["mitigated_probabilities"]
                self.assertGreater(mit_probs.get("00", 0.0) + mit_probs.get("11", 0.0), 0.90)
                self.assertEqual(final_j2["job"]["result"]["num_qubits"], 120)

                # 5. Fault-Tolerant QEC & Enterprise QKMS Key Pool Persistence
                code, qec_out = app.handle_api(
                    "POST",
                    "/api/v1/qec/evaluate",
                    body={"code": "steane7", "logical_state": "+", "pauli": "Y", "corrupted_qubit": 5},
                )
                self.assertEqual(code, 200)
                self.assertTrue(qec_out["qec_result"]["logical_preserved"])

                code, qkms_out = app.handle_api(
                    "POST",
                    "/api/v1/security/qkms",
                    body={"mode": "e91_distill", "eavesdrop_rate": 0.0},
                )
                self.assertEqual(code, 200)
                self.assertIsNotNone(qkms_out["key_pool_entry"])

                code, keys_resp = app.handle_api("GET", "/api/v1/security/keys")
                self.assertEqual(code, 200)
                self.assertEqual(len(keys_resp["keys"]), 1)

            finally:
                app.close()


if __name__ == "__main__":
    unittest.main()
