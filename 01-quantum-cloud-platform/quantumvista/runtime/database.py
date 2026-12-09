"""
QuantumVista — Thread-Safe SQLite WAL Persistence Engine (量子云任务与标定持久化存储层)
=======================================================================================

管理三张核心生产级数据表:
1. quantum_jobs        : 量子云作业全生命周期记录（排队优先级、编译产物、含噪与读出缓解分布、耗时统计）
2. calibration_records : 物理量子芯片每日自动标定快照库（Rabi 幅度、T1、T2*、Clifford RB 保真度）
3. qkd_key_pool        : 经 Cascade 纠错与 Toeplitz 隐私放大出库的量子安全对称密钥池
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class QuantumRuntimeDB:
    """线程安全的 SQLite (WAL 模式) 存储仓储层."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        # 若使用内存库则在单持久连接上加锁复用；文件库同样保持长连接 + WAL 高并发读
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            if self.db_path != ":memory:":
                cur.execute("PRAGMA journal_mode=WAL;")
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS quantum_jobs (
                    job_id TEXT PRIMARY KEY,
                    job_name TEXT NOT NULL,
                    job_type TEXT NOT NULL,
                    backend_id TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 5,
                    opt_level INTEGER NOT NULL DEFAULT 3,
                    shots INTEGER NOT NULL DEFAULT 1024,
                    mitigate_readout INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    result_json TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    completed_at TEXT,
                    elapsed_ms REAL
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_created ON quantum_jobs(created_at DESC);

                CREATE TABLE IF NOT EXISTS calibration_records (
                    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    backend_id TEXT NOT NULL,
                    qubit_id INTEGER NOT NULL,
                    calibrated_pi_amp REAL NOT NULL,
                    fitted_t1_us REAL NOT NULL,
                    fitted_t2_us REAL NOT NULL,
                    rb_fidelity REAL NOT NULL,
                    raw_json TEXT NOT NULL,
                    calibrated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS qkd_key_pool (
                    key_id TEXT PRIMARY KEY,
                    protocol TEXT NOT NULL,
                    metric_value REAL NOT NULL,
                    key_length_bits INTEGER NOT NULL,
                    key_fingerprint_hex TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def create_job(
        self,
        job_id: str,
        job_name: str,
        job_type: str,
        backend_id: str,
        priority: int,
        opt_level: int,
        shots: int,
        mitigate_readout: bool,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = _utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO quantum_jobs (
                    job_id, job_name, job_type, backend_id, priority, opt_level,
                    shots, mitigate_readout, status, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'QUEUED', ?, ?)
                """,
                (
                    job_id,
                    job_name,
                    job_type,
                    backend_id,
                    priority,
                    opt_level,
                    shots,
                    1 if mitigate_readout else 0,
                    json.dumps(payload, ensure_ascii=False),
                    now,
                ),
            )
            self._conn.commit()
        return self.get_job(job_id)  # type: ignore[return-value]

    def update_job_status(
        self,
        job_id: str,
        status: str,
        result: Optional[Dict[str, Any]] = None,
        error_message: Optional[str] = None,
        elapsed_ms: Optional[float] = None,
    ) -> None:
        comp_at = _utc_now_iso() if status in ("COMPLETED", "FAILED") else None
        with self._lock:
            self._conn.execute(
                """
                UPDATE quantum_jobs
                SET status = ?,
                    result_json = COALESCE(?, result_json),
                    error_message = COALESCE(?, error_message),
                    completed_at = COALESCE(?, completed_at),
                    elapsed_ms = COALESCE(?, elapsed_ms)
                WHERE job_id = ?
                """,
                (
                    status,
                    json.dumps(result, ensure_ascii=False) if result is not None else None,
                    error_message,
                    comp_at,
                    elapsed_ms,
                    job_id,
                ),
            )
            self._conn.commit()

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM quantum_jobs WHERE job_id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        return self._row_to_job_dict(row)

    def list_jobs(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM quantum_jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_job_dict(r) for r in rows]

    @staticmethod
    def _row_to_job_dict(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["mitigate_readout"] = bool(d["mitigate_readout"])
        d["payload"] = json.loads(d.pop("payload_json"))
        r_json = d.pop("result_json")
        d["result"] = json.loads(r_json) if r_json else None
        return d

    def insert_calibration(self, cal_data: Dict[str, Any]) -> int:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO calibration_records (
                    backend_id, qubit_id, calibrated_pi_amp, fitted_t1_us,
                    fitted_t2_us, rb_fidelity, raw_json, calibrated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cal_data["backend_id"],
                    cal_data["qubit_id"],
                    cal_data["calibrated_pi_amp"],
                    cal_data["fitted_t1_us"],
                    cal_data["fitted_t2_us"],
                    cal_data["rb_fidelity"],
                    json.dumps(cal_data, ensure_ascii=False),
                    _utc_now_iso(),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_calibrations(self, backend_id: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            if backend_id:
                rows = self._conn.execute(
                    "SELECT * FROM calibration_records WHERE backend_id = ? ORDER BY record_id DESC LIMIT ?",
                    (backend_id, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM calibration_records ORDER BY record_id DESC LIMIT ?", (limit,)
                ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["details"] = json.loads(item.pop("raw_json"))
            out.append(item)
        return out

    def store_distilled_key(
        self,
        key_id: str,
        protocol: str,
        metric_value: float,
        key_length_bits: int,
        key_fingerprint_hex: str,
    ) -> Dict[str, Any]:
        now = _utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO qkd_key_pool (
                    key_id, protocol, metric_value, key_length_bits, key_fingerprint_hex, status, created_at
                ) VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?)
                """,
                (key_id, protocol, metric_value, key_length_bits, key_fingerprint_hex[:64], now),
            )
            self._conn.commit()
        return {
            "key_id": key_id,
            "protocol": protocol,
            "metric_value": metric_value,
            "key_length_bits": key_length_bits,
            "key_fingerprint_hex": key_fingerprint_hex[:64],
            "status": "ACTIVE",
            "created_at": now,
        }

    def list_distilled_keys(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM qkd_key_pool ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def summary_counts(self) -> Dict[str, int]:
        with self._lock:
            j_cnt = self._conn.execute("SELECT COUNT(*) FROM quantum_jobs").fetchone()[0]
            c_cnt = self._conn.execute("SELECT COUNT(*) FROM calibration_records").fetchone()[0]
            k_cnt = self._conn.execute("SELECT COUNT(*) FROM qkd_key_pool").fetchone()[0]
        return {"total_jobs": j_cnt, "total_calibrations": c_cnt, "stored_qkd_keys": k_cnt}

    def close(self) -> None:
        with self._lock:
            self._conn.close()
