"""
QuantumVista — Production RESTful API & Full-Stack Web Workbench Server
=======================================================================

采用六边形整洁架构 (Hexagonal Clean Architecture)，将核心路由分发器 `QuantumVistaPlatformApp.handle_api()`
与底层 HTTP 传输层解耦，既支持高并发多线程 `ThreadingHTTPServer` 生产部署，
又支持在无网络沙箱/CI 环境中以毫秒级零端口开销完成 100% 端到端集成测试！

RESTful API v1 路由矩阵:
- GET  /api/v1/health                  : 系统运行状态、SQLite 存储统计与后端在线率
- GET  /api/v1/backends                : 获取全部 10Q~12Q 虚拟量子处理器概览
- GET  /api/v1/backends/<backend_id>   : 获取指定芯片逐比特频率、T1/T2、读出误差与耦合器图谱
- POST /api/v1/calibrate               : 触发指定比特四阶段自动测控标定 (Rabi/T1/Ramsey/RB) 并落库
- GET  /api/v1/calibrations            : 查询历史芯片标定记录
- POST /api/v1/compile                 : 运行 O0~O3 工业级 DAG/SABRE/XY4-DD/Virtual-Z 脉冲编译器对比
- POST /api/v1/jobs                    : 提交异步/同步量子作业至优先级队列
- GET  /api/v1/jobs                    : 查询任务队列列表
- GET  /api/v1/jobs/<job_id>           : 查询单任务状态与完整测量/缓解产物
- POST /api/v1/qec/evaluate            : 运行 Steane [[7,1,3]] / Shor [[9,1,3]] 容错纠错与阈值分析
- POST /api/v1/security/qkms           : 执行诱骗态抗 PNS 分析或 E91+Cascade+Toeplitz 密钥蒸馏入池
- GET  /api/v1/security/keys           : 查看已入池的信息论安全量子密钥指纹列表
- POST /api/v1/benchmarks/qv           : 执行整机量子体积 (Quantum Volume) 标准认证
"""

from __future__ import annotations

import json
import mimetypes
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from ..compiler import from_qasm2
from ..dag_compiler import QuantumPassManager
from ..hardware import BACKEND_FLEET, calibrate_qubit_pipeline, get_backend
from ..runtime import QuantumJobManager, QuantumRuntimeDB
from ..security import analyze_decoy_state_bb84, compute_qkd_rate_vs_distance, run_full_qkms_pipeline
from ..simulators import evaluate_steane_threshold_curve, run_shor_9qubit_qec, run_steane_7qubit_qec
from ..verticals import benchmark_quantum_volume


class QuantumVistaPlatformApp:
    """QuantumVista 企业级后端应用内核."""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        start_worker: bool = True,
    ) -> None:
        self.started_at = time.time()
        self.db = QuantumRuntimeDB(db_path=db_path)
        self.jobs = QuantumJobManager(self.db, start_background_worker=start_worker)
        repo_root = Path(__file__).resolve().parents[2]
        dist_dir = repo_root / "web_dist"
        self.web_root = dist_dir if (dist_dir / "index.html").is_file() else (repo_root / "web")

    def close(self) -> None:
        self.jobs.shutdown()
        self.db.close()

    def handle_api(
        self,
        method: str,
        path: str,
        query: Optional[Dict[str, List[str]]] = None,
        body: Optional[Dict[str, Any]] = None,
    ) -> Tuple[int, Dict[str, Any]]:
        m = method.upper()
        p = path.rstrip("/") or "/"
        q = query or {}
        b = body or {}

        try:
            if m == "GET" and p in ("/api/health", "/api/v1/health"):
                return (
                    200,
                    {
                        "status": "ok",
                        "platform": "QuantumVista Enterprise",
                        "version": "2.0.0",
                        "uptime_sec": round(time.time() - self.started_at, 2),
                        "registered_backends": list(BACKEND_FLEET.keys()),
                        "storage_metrics": self.db.summary_counts(),
                    },
                )

            if m == "GET" and p == "/api/v1/backends":
                return (
                    200,
                    {
                        "backends": [v.to_dict() for v in BACKEND_FLEET.values()],
                    },
                )

            if m == "GET" and p.startswith("/api/v1/backends/"):
                bid = p.split("/")[-1]
                return (200, get_backend(bid).to_dict())

            if m == "POST" and p == "/api/v1/calibrate":
                bid = str(b.get("backend_id", "wukong_12q_grid"))
                qid = int(b.get("qubit_id", 1))
                backend = get_backend(bid)
                cal = calibrate_qubit_pipeline(backend, qubit_id=qid)
                rec_id = self.db.insert_calibration(cal)
                return (200, {"record_id": rec_id, "calibration": cal})

            if m == "GET" and p == "/api/v1/calibrations":
                bid_filter = q.get("backend_id", [None])[0]
                return (200, {"calibrations": self.db.list_calibrations(backend_id=bid_filter)})

            if m == "POST" and p == "/api/v1/compile":
                qasm_src = str(
                    b.get(
                        "qasm",
                        'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\nh q[0];\ncx q[0],q[3];\nccx q[0],q[1],q[3];',
                    )
                )
                bid = str(b.get("backend_id", "wukong_12q_grid"))
                opt_level = int(b.get("opt_level", 3))
                compare_all = bool(b.get("compare_all_levels", True))

                qc = from_qasm2(qasm_src)
                backend = get_backend(bid)
                primary = QuantumPassManager(backend, optimization_level=opt_level).compile(qc).to_summary_dict()

                level_matrix = []
                if compare_all:
                    for lv in (0, 1, 2, 3):
                        art_lv = QuantumPassManager(backend, optimization_level=lv).compile(qc)
                        level_matrix.append(
                            {
                                "opt_level": f"O{lv}",
                                "initial_layout": art_lv.initial_layout,
                                "inserted_swaps": art_lv.inserted_swaps,
                                "compiled_depth": art_lv.compiled_stats["dag_depth"],
                                "physical_pulses": art_lv.schedule_bundle["physical_awg_pulses"],
                                "dd_sequences": art_lv.schedule_bundle["xy4_dd_sequences_inserted"],
                                "estimated_fidelity": round(art_lv.estimated_fidelity, 5),
                            }
                        )
                return (200, {"primary": primary, "level_comparison": level_matrix})

            if m == "POST" and p == "/api/v1/jobs":
                job = self.jobs.submit_job(
                    job_type=str(b.get("job_type", "CIRCUIT_QASM")),
                    job_name=str(b.get("job_name", "workbench_job")),
                    backend_id=str(b.get("backend_id", "wukong_12q_grid")),
                    priority=int(b.get("priority", 5)),
                    opt_level=int(b.get("opt_level", 3)),
                    shots=int(b.get("shots", 1024)),
                    mitigate_readout=bool(b.get("mitigate_readout", True)),
                    payload=dict(b.get("payload", {})),
                    run_sync=bool(b.get("run_sync", False)),
                )
                return (201, {"job": job})

            if m == "GET" and p == "/api/v1/jobs":
                return (200, {"jobs": self.db.list_jobs(limit=30)})

            if m == "GET" and p.startswith("/api/v1/jobs/"):
                jid = p.split("/")[-1]
                job = self.db.get_job(jid)
                if job is None:
                    return (404, {"error": f"Job '{jid}' not found."})
                return (200, {"job": job})

            if m == "POST" and p == "/api/v1/qec/evaluate":
                code_type = str(b.get("code", "steane7")).lower()
                logical_state = str(b.get("logical_state", "+"))
                pauli = str(b.get("pauli", "Y"))
                qubit = int(b.get("corrupted_qubit", 4))
                include_curve = bool(b.get("include_threshold_curve", False))

                if code_type.startswith("shor"):
                    single = run_shor_9qubit_qec(logical_state, pauli, min(8, qubit))
                else:
                    single = run_steane_7qubit_qec(logical_state, pauli, min(6, qubit))

                curve = evaluate_steane_threshold_curve(trials_per_point=180) if include_curve else None
                return (200, {"qec_result": single, "threshold_curve": curve})

            if m == "POST" and p == "/api/v1/security/qkms":
                mode = str(b.get("mode", "e91_distill")).lower()
                if mode == "decoy_bb84":
                    dist_km = float(b.get("distance_km", 50.0))
                    pns = bool(b.get("pns_attack_active", False))
                    rep = analyze_decoy_state_bb84(distance_km=dist_km, pns_attack_active=pns)
                    curve = compute_qkd_rate_vs_distance(max_km=120.0, step_km=15.0)
                    return (200, {"decoy_analysis": rep, "distance_curve": curve})

                eve = float(b.get("eavesdrop_rate", 0.0))
                res = run_full_qkms_pipeline(num_pairs=2400, eavesdrop_rate=eve)
                stored_record = None
                if res["status"] == "KEY_DISTILLED_READY":
                    pa = res["privacy_amplification"]
                    stored_record = self.db.store_distilled_key(
                        key_id=f"qkey-{uuid.uuid4().hex[:10]}",
                        protocol="E91-Cascade-Toeplitz",
                        metric_value=float(res["e91_summary"]["chsh_s_value"]),
                        key_length_bits=int(pa["final_secure_length"]),
                        key_fingerprint_hex=str(pa["final_key_hex"]),
                    )
                return (200, {"pipeline": res, "key_pool_entry": stored_record})

            if m == "GET" and p == "/api/v1/security/keys":
                return (200, {"keys": self.db.list_distilled_keys()})

            if m == "POST" and p == "/api/v1/benchmarks/qv":
                bid = str(b.get("backend_id", "heron_12q_heavyhex"))
                max_w = int(b.get("max_width", 4))
                return (200, benchmark_quantum_volume(backend_id=bid, max_width=max_w, trials_per_width=6))

            return (404, {"error": f"Unknown API endpoint: {m} {p}"})

        except KeyError as exc:
            return (404, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            return (400, {"error": str(exc)})


def run_production_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    db_path: str = "data/quantumvista.db",
) -> None:
    """启动集成了 SQLite WAL、后台量子作业队列与静态前端实验室的全栈 HTTP 服务."""
    app = QuantumVistaPlatformApp(db_path=db_path, start_worker=True)
    mimetypes.add_type("text/javascript", ".mjs")

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(raw)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path.startswith("/api/"):
                code, out = app.handle_api("GET", parsed.path, parse_qs(parsed.query), None)
                self._send_json(code, out)
                return

            rel = "index.html" if parsed.path in ("", "/") else parsed.path.lstrip("/")
            target = (app.web_root / rel).resolve()
            if not str(target).startswith(str(app.web_root.resolve())) or not target.is_file():
                self.send_error(404, "File Not Found")
                return
            data = target.read_bytes()
            ctype, _ = mimetypes.guess_type(str(target))
            self.send_response(200)
            self.send_header("Content-Type", f"{ctype or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body_obj = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except json.JSONDecodeError:
                self._send_json(400, {"error": "Invalid JSON request body."})
                return
            code, out = app.handle_api("POST", parsed.path, parse_qs(parsed.query), body_obj)
            self._send_json(code, out)

        def log_message(self, fmt: str, *args: Any) -> None:
            return  # 保持控制台清爽

    httpd = ThreadingHTTPServer((host, port), Handler)
    print("=" * 72)
    print("  QuantumVista Enterprise v2.0 — 全栈量子云运行时与测控工作台已启动！")
    print(f"  Web 工作台地址 : http://{host}:{port}")
    print(f"  REST API 基地址: http://{host}:{port}/api/v1/health")
    print(f"  SQLite 存储引擎: {db_path} (WAL Mode)")
    print("=" * 72)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        app.close()
