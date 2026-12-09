"""
QuantumVista Cloud v7.0 — SQLAlchemy 2.0 Pluggable Persistence Layer (SQLite / MySQL)
======================================================================================

对标国盾量子 / 本源量子云平台持久化架构要求：
- 基于 SQLAlchemy 2.0 Declarative ORM，通过 `QV_DATABASE_URL` 环境变量无缝切换：
  * 本地开发 / 单元测试：`sqlite:///./data/quantumvista_cloud.db` (自动开启 WAL 模式) 或 `sqlite:///:memory:`
  * 生产容器集群：`mysql+pymysql://qv_user:qv_pass@mysql:3306/quantumvista?charset=utf8mb4`
- 管理 6 张核心云平台表：
  1. `quantum_jobs`        : 量子云作业调度与结果表（含租户归属 `tenant_id` 与组合索引）
  2. `calibration_records` : 量子芯片自动标定历史快照表
  3. `qkd_key_pool`        : 量子安全密钥池
  4. `tenant_api_keys`     : 多租户 API Key 鉴权与配额表
  5. `cloud_audit_logs`    : 云网关调用审计日志表
  6. `workspace_circuits`  : 持久化工程量子线路工作区项目表
"""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text, create_engine, event, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat(timespec="milliseconds")


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class Base(DeclarativeBase):
    pass


class QuantumJobORM(Base):
    __tablename__ = "quantum_jobs"
    __table_args__ = (
        Index("idx_cloud_jobs_created", "created_at"),
        Index("idx_cloud_jobs_tenant_status", "tenant_id", "status"),
    )

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, default="default-tenant")
    job_name: Mapped[str] = mapped_column(String(128), nullable=False)
    job_type: Mapped[str] = mapped_column(String(48), nullable=False)
    backend_id: Mapped[str] = mapped_column(String(64), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    opt_level: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    shots: Mapped[int] = mapped_column(Integer, nullable=False, default=1024)
    mitigate_readout: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="QUEUED")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    result_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
    completed_at: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    elapsed_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


class CalibrationORM(Base):
    __tablename__ = "calibration_records"

    record_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    backend_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    qubit_id: Mapped[int] = mapped_column(Integer, nullable=False)
    calibrated_pi_amp: Mapped[float] = mapped_column(Float, nullable=False)
    fitted_t1_us: Mapped[float] = mapped_column(Float, nullable=False)
    fitted_t2_us: Mapped[float] = mapped_column(Float, nullable=False)
    rb_fidelity: Mapped[float] = mapped_column(Float, nullable=False)
    raw_json: Mapped[str] = mapped_column(Text, nullable=False)
    calibrated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class QkdKeyORM(Base):
    __tablename__ = "qkd_key_pool"

    key_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    protocol: Mapped[str] = mapped_column(String(64), nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    key_length_bits: Mapped[int] = mapped_column(Integer, nullable=False)
    key_fingerprint_hex: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)


class TenantApiKeyORM(Base):
    __tablename__ = "tenant_api_keys"

    key_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    key_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="researcher")
    rate_limit_rpm: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)


class CloudAuditLogORM(Base):
    __tablename__ = "cloud_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    path: Mapped[str] = mapped_column(String(256), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)


class WorkspaceCircuitORM(Base):
    __tablename__ = "workspace_circuits"
    __table_args__ = (
        Index("idx_workspace_circuits_updated", "updated_at"),
        Index("idx_workspace_circuits_backend", "backend_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, default="quantum-lab-demo", index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    qasm: Mapped[str] = mapped_column(Text, nullable=False)
    backend_id: Mapped[str] = mapped_column(String(64), nullable=False, default="wukong_12q_grid")
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    num_qubits: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    gate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_template: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


DEFAULT_STARTER_CIRCUITS: List[Dict[str, Any]] = [
    {
        "id": "circ-bell-ghz-4q",
        "name": "Bell-GHZ Entanglement Benchmark",
        "description": "4 比特 GHZ 最大纠缠态制备与 QPU 耦合拓扑 SABRE 路由基准线路。",
        "backend_id": "wukong_12q_grid",
        "tags": ["entanglement", "benchmark", "clifford"],
        "num_qubits": 4,
        "gate_count": 4,
        "qasm": (
            'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\ncreg c[4];\n'
            "h q[0];\ncx q[0],q[1];\ncx q[1],q[2];\ncx q[2],q[3];\n"
            "measure q[0] -> c[0];\nmeasure q[1] -> c[1];\nmeasure q[2] -> c[2];\nmeasure q[3] -> c[3];"
        ),
    },
    {
        "id": "circ-qaoa-maxcut-4q",
        "name": "QAOA MaxCut 4Q",
        "description": "4 节点环形图 p=1 深度 QAOA MaxCut 拟设线路（含 ZZ 代价哈密顿量相位小件与 Rx 混合层）。",
        "backend_id": "heron_12q_heavyhex",
        "tags": ["qaoa", "optimization", "combinatorial"],
        "num_qubits": 4,
        "gate_count": 20,
        "qasm": (
            'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\ncreg c[4];\n'
            "h q[0];\nh q[1];\nh q[2];\nh q[3];\n"
            "cx q[0],q[1];\nrz(0.785398) q[1];\ncx q[0],q[1];\n"
            "cx q[1],q[2];\nrz(0.785398) q[2];\ncx q[1],q[2];\n"
            "cx q[2],q[3];\nrz(0.785398) q[3];\ncx q[2],q[3];\n"
            "cx q[0],q[3];\nrz(0.785398) q[3];\ncx q[0],q[3];\n"
            "rx(0.628319) q[0];\nrx(0.628319) q[1];\nrx(0.628319) q[2];\nrx(0.628319) q[3];\n"
            "measure q[0] -> c[0];\nmeasure q[1] -> c[1];\nmeasure q[2] -> c[2];\nmeasure q[3] -> c[3];"
        ),
    },
    {
        "id": "circ-h2-vqe-ansatz",
        "name": "H2 VQE Ansatz",
        "description": "基于奇偶约化映射的 2 比特 H2 STO-3G UCCSD 变分拟设线路（平衡键长 R=0.735 Å）。",
        "backend_id": "wukong_12q_grid",
        "tags": ["chemistry", "vqe", "uccsd"],
        "num_qubits": 2,
        "gate_count": 6,
        "qasm": (
            'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\ncreg c[2];\n'
            "x q[0];\nry(0.223400) q[0];\nry(-0.223400) q[1];\n"
            "cx q[0],q[1];\nrz(0.111700) q[1];\ncx q[0],q[1];\n"
            "measure q[0] -> c[0];\nmeasure q[1] -> c[1];"
        ),
    },
    {
        "id": "circ-qec-bitflip-3q",
        "name": "3Q Bit-Flip QEC Encoder",
        "description": "3 比特重复码比特翻转逻辑编码线路与双辅助比特奇偶综合征提取电路。",
        "backend_id": "heron_12q_heavyhex",
        "tags": ["qec", "ftqc", "syndrome"],
        "num_qubits": 5,
        "gate_count": 7,
        "qasm": (
            'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[5];\ncreg c[5];\n'
            "ry(0.785398) q[0];\ncx q[0],q[1];\ncx q[0],q[2];\n"
            "cx q[0],q[3];\ncx q[1],q[3];\ncx q[1],q[4];\ncx q[2],q[4];\n"
            "measure q[3] -> c[3];\nmeasure q[4] -> c[4];"
        ),
    },
]


class CloudRepository:
    """SQLAlchemy 2.0 统一云仓储层，完全兼容 QuantumJobManager 与 MySQL/SQLite 双引擎."""

    DEMO_API_KEY = "qv-demo-key-2026"

    def __init__(self, database_url: str = "sqlite:///:memory:") -> None:
        self.database_url = database_url
        self.driver_name = "mysql" if database_url.startswith("mysql") else "sqlite"

        engine_kwargs: Dict[str, Any] = {"future": True}
        if self.driver_name == "sqlite":
            if ":memory:" in database_url:
                engine_kwargs["connect_args"] = {"check_same_thread": False}
                engine_kwargs["poolclass"] = StaticPool
            else:
                # 确保 SQLite 文件父目录存在
                raw_path = database_url.replace("sqlite:///", "", 1)
                Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
                engine_kwargs["connect_args"] = {"check_same_thread": False}
        else:
            # MySQL / PostgreSQL 生产连接池配置
            engine_kwargs["pool_pre_ping"] = True
            engine_kwargs["pool_size"] = 10
            engine_kwargs["max_overflow"] = 20

        self.engine = create_engine(database_url, **engine_kwargs)

        if self.driver_name == "sqlite" and ":memory:" not in database_url:
            @event.listens_for(self.engine, "connect")
            def _set_sqlite_wal(dbapi_conn: Any, _connection_record: Any) -> None:
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.execute("PRAGMA synchronous=NORMAL;")
                cursor.close()

        self._session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        Base.metadata.create_all(self.engine)
        self._seed_demo_tenant()
        self._seed_workspace_circuits()

    def _seed_demo_tenant(self) -> None:
        with self._session_factory() as session:
            existing = session.execute(
                select(TenantApiKeyORM).where(TenantApiKeyORM.key_hash == hash_api_key(self.DEMO_API_KEY))
            ).scalar_one_or_none()
            if existing is None:
                session.add(
                    TenantApiKeyORM(
                        key_id="key-demo-admin",
                        tenant_id="quantum-lab-demo",
                        key_prefix=self.DEMO_API_KEY[:11] + "...",
                        key_hash=hash_api_key(self.DEMO_API_KEY),
                        role="admin",
                        rate_limit_rpm=600,
                        is_active=True,
                        created_at=_utc_now_iso(),
                    )
                )
                session.commit()

    def _seed_workspace_circuits(self) -> None:
        with self._session_factory() as session:
            existing_cnt = session.execute(select(func.count()).select_from(WorkspaceCircuitORM)).scalar_one()
            if int(existing_cnt) > 0:
                return
            now = _utc_now_iso()
            for item in DEFAULT_STARTER_CIRCUITS:
                session.add(
                    WorkspaceCircuitORM(
                        id=item["id"],
                        tenant_id="quantum-lab-demo",
                        name=item["name"],
                        description=item["description"],
                        qasm=item["qasm"],
                        backend_id=item["backend_id"],
                        tags_json=json.dumps(item["tags"], ensure_ascii=False),
                        num_qubits=int(item["num_qubits"]),
                        gate_count=int(item["gate_count"]),
                        is_template=True,
                        created_at=now,
                        updated_at=now,
                    )
                )
            session.commit()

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
        tenant_id: str = "quantum-lab-demo",
    ) -> Dict[str, Any]:
        now = _utc_now_iso()
        with self._session_factory() as session:
            obj = QuantumJobORM(
                job_id=job_id,
                tenant_id=tenant_id,
                job_name=job_name,
                job_type=job_type,
                backend_id=backend_id,
                priority=priority,
                opt_level=opt_level,
                shots=shots,
                mitigate_readout=mitigate_readout,
                status="QUEUED",
                payload_json=json.dumps(payload, ensure_ascii=False),
                created_at=now,
            )
            session.add(obj)
            session.commit()
            return self._job_to_dict(obj)

    def update_job_status(
        self,
        job_id: str,
        status: str,
        result: Optional[Dict[str, Any]] = None,
        error_message: Optional[str] = None,
        elapsed_ms: Optional[float] = None,
    ) -> None:
        with self._session_factory() as session:
            obj = session.get(QuantumJobORM, job_id)
            if obj is None:
                return
            obj.status = status
            if result is not None:
                obj.result_json = json.dumps(result, ensure_ascii=False)
            if error_message is not None:
                obj.error_message = error_message
            if elapsed_ms is not None:
                obj.elapsed_ms = elapsed_ms
            if status in ("COMPLETED", "FAILED"):
                obj.completed_at = _utc_now_iso()
            session.commit()

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._session_factory() as session:
            obj = session.get(QuantumJobORM, job_id)
            return self._job_to_dict(obj) if obj else None

    def list_jobs(self, limit: int = 30, tenant_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._session_factory() as session:
            stmt = select(QuantumJobORM)
            if tenant_id:
                stmt = stmt.where(QuantumJobORM.tenant_id == tenant_id)
            stmt = stmt.order_by(QuantumJobORM.created_at.desc()).limit(limit)
            rows = session.execute(stmt).scalars().all()
            return [self._job_to_dict(r) for r in rows]

    @staticmethod
    def _job_to_dict(obj: QuantumJobORM) -> Dict[str, Any]:
        return {
            "job_id": obj.job_id,
            "tenant_id": obj.tenant_id,
            "job_name": obj.job_name,
            "job_type": obj.job_type,
            "backend_id": obj.backend_id,
            "priority": obj.priority,
            "opt_level": obj.opt_level,
            "shots": obj.shots,
            "mitigate_readout": obj.mitigate_readout,
            "status": obj.status,
            "payload": json.loads(obj.payload_json),
            "result": json.loads(obj.result_json) if obj.result_json else None,
            "error_message": obj.error_message,
            "created_at": obj.created_at,
            "completed_at": obj.completed_at,
            "elapsed_ms": obj.elapsed_ms,
        }

    def insert_calibration(self, cal_data: Dict[str, Any]) -> int:
        with self._session_factory() as session:
            rec = CalibrationORM(
                backend_id=cal_data["backend_id"],
                qubit_id=int(cal_data["qubit_id"]),
                calibrated_pi_amp=float(cal_data["calibrated_pi_amp"]),
                fitted_t1_us=float(cal_data["fitted_t1_us"]),
                fitted_t2_us=float(cal_data["fitted_t2_us"]),
                rb_fidelity=float(cal_data["rb_fidelity"]),
                raw_json=json.dumps(cal_data, ensure_ascii=False),
                calibrated_at=_utc_now_iso(),
            )
            session.add(rec)
            session.commit()
            return int(rec.record_id)

    def list_calibrations(self, backend_id: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        with self._session_factory() as session:
            stmt = select(CalibrationORM)
            if backend_id:
                stmt = stmt.where(CalibrationORM.backend_id == backend_id)
            stmt = stmt.order_by(CalibrationORM.record_id.desc()).limit(limit)
            rows = session.execute(stmt).scalars().all()
            return [
                {
                    "record_id": r.record_id,
                    "backend_id": r.backend_id,
                    "qubit_id": r.qubit_id,
                    "calibrated_pi_amp": r.calibrated_pi_amp,
                    "fitted_t1_us": r.fitted_t1_us,
                    "fitted_t2_us": r.fitted_t2_us,
                    "rb_fidelity": r.rb_fidelity,
                    "calibrated_at": r.calibrated_at,
                    "details": json.loads(r.raw_json),
                }
                for r in rows
            ]

    def store_distilled_key(
        self,
        key_id: str,
        protocol: str,
        metric_value: float,
        key_length_bits: int,
        key_fingerprint_hex: str,
    ) -> Dict[str, Any]:
        now = _utc_now_iso()
        with self._session_factory() as session:
            row = QkdKeyORM(
                key_id=key_id,
                protocol=protocol,
                metric_value=metric_value,
                key_length_bits=key_length_bits,
                key_fingerprint_hex=key_fingerprint_hex[:64],
                status="ACTIVE",
                created_at=now,
            )
            session.add(row)
            session.commit()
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
        with self._session_factory() as session:
            rows = session.execute(
                select(QkdKeyORM).order_by(QkdKeyORM.created_at.desc()).limit(limit)
            ).scalars().all()
            return [
                {
                    "key_id": r.key_id,
                    "protocol": r.protocol,
                    "metric_value": r.metric_value,
                    "key_length_bits": r.key_length_bits,
                    "key_fingerprint_hex": r.key_fingerprint_hex,
                    "status": r.status,
                    "created_at": r.created_at,
                }
                for r in rows
            ]

    def create_api_key(
        self,
        tenant_id: str,
        role: str = "researcher",
        rate_limit_rpm: int = 120,
    ) -> Dict[str, Any]:
        raw_key = f"qv-{secrets.token_hex(16)}"
        key_id = f"key-{secrets.token_hex(6)}"
        now = _utc_now_iso()
        with self._session_factory() as session:
            rec = TenantApiKeyORM(
                key_id=key_id,
                tenant_id=tenant_id,
                key_prefix=raw_key[:11] + "...",
                key_hash=hash_api_key(raw_key),
                role=role,
                rate_limit_rpm=rate_limit_rpm,
                is_active=True,
                created_at=now,
            )
            session.add(rec)
            session.commit()
        return {
            "key_id": key_id,
            "tenant_id": tenant_id,
            "api_key": raw_key,
            "key_prefix": raw_key[:11] + "...",
            "role": role,
            "rate_limit_rpm": rate_limit_rpm,
            "created_at": now,
        }

    def verify_api_key(self, raw_key: str) -> Optional[Dict[str, Any]]:
        h = hash_api_key(raw_key)
        with self._session_factory() as session:
            rec = session.execute(
                select(TenantApiKeyORM).where(
                    TenantApiKeyORM.key_hash == h,
                    TenantApiKeyORM.is_active.is_(True),
                )
            ).scalar_one_or_none()
            if rec is None:
                return None
            return {
                "key_id": rec.key_id,
                "tenant_id": rec.tenant_id,
                "role": rec.role,
                "rate_limit_rpm": rec.rate_limit_rpm,
            }

    def list_api_keys(self) -> List[Dict[str, Any]]:
        with self._session_factory() as session:
            rows = session.execute(select(TenantApiKeyORM).order_by(TenantApiKeyORM.created_at.desc())).scalars().all()
            return [
                {
                    "key_id": r.key_id,
                    "tenant_id": r.tenant_id,
                    "key_prefix": r.key_prefix,
                    "role": r.role,
                    "rate_limit_rpm": r.rate_limit_rpm,
                    "is_active": r.is_active,
                    "created_at": r.created_at,
                }
                for r in rows
            ]

    def record_audit_event(
        self,
        request_id: str,
        tenant_id: str,
        method: str,
        path: str,
        status_code: int,
        latency_ms: float,
    ) -> None:
        with self._session_factory() as session:
            session.add(
                CloudAuditLogORM(
                    request_id=request_id,
                    tenant_id=tenant_id,
                    method=method,
                    path=path,
                    status_code=status_code,
                    latency_ms=round(latency_ms, 2),
                    created_at=_utc_now_iso(),
                )
            )
            session.commit()

    def list_audit_events(self, limit: int = 40) -> List[Dict[str, Any]]:
        with self._session_factory() as session:
            rows = session.execute(
                select(CloudAuditLogORM).order_by(CloudAuditLogORM.id.desc()).limit(limit)
            ).scalars().all()
            return [
                {
                    "id": r.id,
                    "request_id": r.request_id,
                    "tenant_id": r.tenant_id,
                    "method": r.method,
                    "path": r.path,
                    "status_code": r.status_code,
                    "latency_ms": r.latency_ms,
                    "elapsed_ms": r.latency_ms,
                    "created_at": r.created_at,
                }
                for r in rows
            ]

    # ----------------------------- Saved Workspace Circuits CRUD -----------------------------
    @staticmethod
    def _circuit_to_dict(obj: WorkspaceCircuitORM) -> Dict[str, Any]:
        return {
            "id": obj.id,
            "tenant_id": obj.tenant_id,
            "name": obj.name,
            "description": obj.description,
            "qasm": obj.qasm,
            "backend_id": obj.backend_id,
            "tags": json.loads(obj.tags_json) if obj.tags_json else [],
            "num_qubits": int(obj.num_qubits),
            "gate_count": int(obj.gate_count),
            "is_template": bool(obj.is_template),
            "created_at": obj.created_at,
            "updated_at": obj.updated_at,
        }

    def list_workspace_circuits(
        self,
        backend_id: Optional[str] = None,
        tag: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        with self._session_factory() as session:
            stmt = select(WorkspaceCircuitORM)
            if backend_id:
                stmt = stmt.where(WorkspaceCircuitORM.backend_id == backend_id)
            stmt = stmt.order_by(WorkspaceCircuitORM.updated_at.desc(), WorkspaceCircuitORM.id.asc()).limit(limit)
            rows = session.execute(stmt).scalars().all()
            items = [self._circuit_to_dict(r) for r in rows]
        if tag:
            t_low = tag.strip().lower()
            items = [it for it in items if any(str(x).lower() == t_low for x in it["tags"])]
        if search:
            q_low = search.strip().lower()
            items = [
                it
                for it in items
                if q_low in it["name"].lower()
                or q_low in it["description"].lower()
                or any(q_low in str(x).lower() for x in it["tags"])
            ]
        return items

    def get_workspace_circuit(self, circuit_id: str) -> Optional[Dict[str, Any]]:
        with self._session_factory() as session:
            obj = session.get(WorkspaceCircuitORM, circuit_id)
            return self._circuit_to_dict(obj) if obj is not None else None

    def create_workspace_circuit(
        self,
        name: str,
        qasm: str,
        description: str = "",
        backend_id: str = "wukong_12q_grid",
        tags: Optional[Sequence[str]] = None,
        num_qubits: int = 2,
        gate_count: int = 0,
        tenant_id: str = "quantum-lab-demo",
    ) -> Dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Circuit name must not be blank or whitespace-only.")
        circuit_id = f"circ-{uuid.uuid4().hex[:10]}"
        now = _utc_now_iso()
        clean_tags = [str(t).strip() for t in (tags or []) if str(t).strip()][:12]
        with self._session_factory() as session:
            obj = WorkspaceCircuitORM(
                id=circuit_id,
                tenant_id=tenant_id,
                name=clean_name,
                description=description.strip(),
                qasm=qasm,
                backend_id=backend_id,
                tags_json=json.dumps(clean_tags, ensure_ascii=False),
                num_qubits=int(num_qubits),
                gate_count=int(gate_count),
                is_template=False,
                created_at=now,
                updated_at=now,
            )
            session.add(obj)
            session.commit()
            return self._circuit_to_dict(obj)

    def update_workspace_circuit(
        self,
        circuit_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        qasm: Optional[str] = None,
        backend_id: Optional[str] = None,
        tags: Optional[Sequence[str]] = None,
        num_qubits: Optional[int] = None,
        gate_count: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._session_factory() as session:
            obj = session.get(WorkspaceCircuitORM, circuit_id)
            if obj is None:
                return None
            if name is not None:
                clean_name = name.strip()
                if not clean_name:
                    raise ValueError("Circuit name must not be blank or whitespace-only.")
                obj.name = clean_name
            if description is not None:
                obj.description = description.strip()
            if qasm is not None:
                obj.qasm = qasm
            if backend_id is not None:
                obj.backend_id = backend_id
            if tags is not None:
                clean_tags = [str(t).strip() for t in tags if str(t).strip()][:12]
                obj.tags_json = json.dumps(clean_tags, ensure_ascii=False)
            if num_qubits is not None:
                obj.num_qubits = int(num_qubits)
            if gate_count is not None:
                obj.gate_count = int(gate_count)
            obj.updated_at = _utc_now_iso()
            session.commit()
            return self._circuit_to_dict(obj)

    def delete_workspace_circuit(self, circuit_id: str) -> bool:
        with self._session_factory() as session:
            obj = session.get(WorkspaceCircuitORM, circuit_id)
            if obj is None:
                return False
            session.delete(obj)
            session.commit()
            return True

    def backend_job_stats(self) -> Dict[str, Dict[str, int]]:
        with self._session_factory() as session:
            rows = session.execute(
                select(QuantumJobORM.backend_id, QuantumJobORM.status, func.count())
                .group_by(QuantumJobORM.backend_id, QuantumJobORM.status)
            ).all()
        stats: Dict[str, Dict[str, int]] = {}
        for bid, status, cnt in rows:
            bucket = stats.setdefault(str(bid), {"queue_depth": 0, "pending_jobs": 0, "completed_jobs": 0, "failed_jobs": 0})
            c_int = int(cnt)
            if status in ("QUEUED", "COMPILING", "EXECUTING", "MITIGATING"):
                bucket["queue_depth"] += c_int
                bucket["pending_jobs"] += c_int
            elif status == "COMPLETED":
                bucket["completed_jobs"] += c_int
            elif status == "FAILED":
                bucket["failed_jobs"] += c_int
        return stats

    def summary_counts(self) -> Dict[str, Any]:
        with self._session_factory() as session:
            j_cnt = session.execute(select(func.count()).select_from(QuantumJobORM)).scalar_one()
            c_cnt = session.execute(select(func.count()).select_from(CalibrationORM)).scalar_one()
            k_cnt = session.execute(select(func.count()).select_from(QkdKeyORM)).scalar_one()
            t_cnt = session.execute(select(func.count()).select_from(TenantApiKeyORM)).scalar_one()
            a_cnt = session.execute(select(func.count()).select_from(CloudAuditLogORM)).scalar_one()
            w_cnt = session.execute(select(func.count()).select_from(WorkspaceCircuitORM)).scalar_one()
        return {
            "db_driver": self.driver_name,
            "total_jobs": int(j_cnt),
            "total_calibrations": int(c_cnt),
            "stored_qkd_keys": int(k_cnt),
            "active_tenants": int(t_cnt),
            "audit_events": int(a_cnt),
            "saved_circuits": int(w_cnt),
        }

    def close(self) -> None:
        self.engine.dispose()
