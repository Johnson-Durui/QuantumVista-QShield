"""PQC KMS with versioned key rotation, revocation, and SHA-256 hash-chained audit log."""

from __future__ import annotations

import base64
import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from qshield.core.native_bridge import ALGORITHM_SPECS, NativePQCCore
from qshield.db.models import AuditLogEntry, KeyVersion, ManagedKey
from qshield.db.session import DatabaseManager

GENESIS_HASH = "0" * 64

SEED_KEYS: tuple[dict[str, str], ...] = (
    {
        "alias": "prod-api-hybrid-kem",
        "algorithm": "HYBRID-X25519-ML-KEM-768",
        "purpose": "envelope_encryption",
        "description": "生产 API 网关混合抗量子信封加密主密钥（IETF X25519 + ML-KEM-768）",
    },
    {
        "alias": "release-artifact-mldsa65",
        "algorithm": "ML-DSA-65",
        "purpose": "code_signing",
        "description": "软件制品与镜像供应链抗量子签章主密钥（NIST FIPS 204）",
    },
    {
        "alias": "root-ca-slhdsa128f",
        "algorithm": "SLH-DSA-SHAKE-128f",
        "purpose": "pki_root_signing",
        "description": "企业根证书颁发机构无状态哈希签名锚点密钥（NIST FIPS 205）",
    },
    {
        "alias": "archive-vault-mlkem1024",
        "algorithm": "ML-KEM-1024",
        "purpose": "archive_kem",
        "description": "长期归档金库最高安全等级密钥封装主密钥（NIST Level 5）",
    },
)


def compute_audit_entry_hash(
    seq: int,
    prev_hash: str,
    timestamp: str,
    actor: str,
    action: str,
    resource_type: str,
    resource_id: str,
    detail_zh: str,
) -> str:
    """Compute deterministic SHA-256 hash over canonical audit entry fields."""
    canonical = f"{seq}|{prev_hash}|{timestamp}|{actor}|{action}|{resource_type}|{resource_id}|{detail_zh}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class KMSService:
    """Enterprise Post-Quantum Key Management Service & Audit Ledger."""

    def __init__(
        self,
        db: DatabaseManager,
        core: NativePQCCore,
        event_publisher: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.db = db
        self.core = core
        self._event_publisher = event_publisher

    def seed_defaults(self) -> None:
        """Seed 4 realistic active enterprise PQC keys if the KMS database is empty."""
        with self.db.session() as sess:
            existing = sess.scalars(select(ManagedKey.key_id).limit(1)).first()
            if existing is not None:
                return
        for item in SEED_KEYS:
            self.create_key(
                alias=item["alias"],
                algorithm=item["algorithm"],
                purpose=item["purpose"],
                description=item["description"],
                actor="bootstrap",
            )

    def append_audit_event(
        self,
        action: str,
        resource_type: str,
        resource_id: str,
        detail_zh: str,
        actor: str = "sec-admin",
        sess: Session | None = None,
    ) -> dict[str, Any]:
        """Append a SHA-256 hash-chained audit entry and publish to live subscribers."""

        def _insert(active_sess: Session) -> dict[str, Any]:
            last = active_sess.scalars(select(AuditLogEntry).order_by(desc(AuditLogEntry.seq)).limit(1)).first()
            next_seq = 1 if last is None else (last.seq + 1)
            prev_hash = GENESIS_HASH if last is None else last.entry_hash
            ts = datetime.now(timezone.utc).isoformat()
            entry_id = f"aud_{uuid.uuid4().hex[:12]}"
            entry_hash = compute_audit_entry_hash(
                seq=next_seq,
                prev_hash=prev_hash,
                timestamp=ts,
                actor=actor,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                detail_zh=detail_zh,
            )
            row = AuditLogEntry(
                seq=next_seq,
                entry_id=entry_id,
                timestamp=ts,
                actor=actor,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                detail_zh=detail_zh,
                prev_hash=prev_hash,
                entry_hash=entry_hash,
            )
            active_sess.add(row)
            active_sess.flush()
            return self._serialize_audit(row)

        if sess is not None:
            event_dict = _insert(sess)
        else:
            with self.db.session() as own_sess:
                event_dict = _insert(own_sess)

        if self._event_publisher is not None:
            try:
                self._event_publisher(event_dict)
            except Exception:
                pass
        return event_dict

    @staticmethod
    def _serialize_audit(row: AuditLogEntry) -> dict[str, Any]:
        return {
            "seq": row.seq,
            "id": row.entry_id,
            "timestamp": row.timestamp,
            "actor": row.actor,
            "action": row.action,
            "resource_type": row.resource_type,
            "resource_id": row.resource_id,
            "detail_zh": row.detail_zh,
            "prev_hash": row.prev_hash,
            "entry_hash": row.entry_hash,
        }

    @staticmethod
    def _serialize_key(key: ManagedKey) -> dict[str, Any]:
        versions_sorted = sorted(key.versions, key=lambda v: v.version)
        current_ver = next((v for v in versions_sorted if v.version == key.current_version), versions_sorted[-1])
        pk_raw = base64.b64decode(current_ver.public_key_b64)
        pk_hex = pk_raw.hex()
        preview = f"{pk_hex[:32]}...{pk_hex[-16:]}" if len(pk_hex) > 56 else pk_hex
        return {
            "key_id": key.key_id,
            "alias": key.alias,
            "algorithm": key.algorithm,
            "purpose": key.purpose,
            "status": key.status,
            "current_version": key.current_version,
            "versions_count": len(versions_sorted),
            "nist_level": key.nist_level,
            "pk_bytes": current_ver.pk_bytes,
            "sk_bytes": current_ver.sk_bytes,
            "fingerprint_sha256": current_ver.fingerprint_sha256,
            "public_key_hex": pk_hex,
            "public_key_preview": preview,
            "created_at": key.created_at.isoformat(),
            "updated_at": key.updated_at.isoformat(),
            "description": key.description,
            "versions": [
                {
                    "version": v.version,
                    "fingerprint_sha256": v.fingerprint_sha256,
                    "pk_bytes": v.pk_bytes,
                    "status": v.status,
                    "created_at": v.created_at.isoformat(),
                }
                for v in versions_sorted
            ],
        }

    def list_keys(self) -> list[dict[str, Any]]:
        """List all managed keys with version metadata."""
        with self.db.session() as sess:
            rows = sess.scalars(
                select(ManagedKey).options(selectinload(ManagedKey.versions)).order_by(ManagedKey.created_at)
            ).all()
            return [self._serialize_key(r) for r in rows]

    def create_key(
        self,
        alias: str,
        algorithm: str,
        purpose: str = "general",
        description: str = "",
        actor: str = "sec-admin",
    ) -> dict[str, Any]:
        """Generate a real PQC keypair via C++20 core and persist it to KMS."""
        algo_clean = algorithm.strip()
        spec = ALGORITHM_SPECS.get(algo_clean)
        if spec is None:
            supported = ", ".join(ALGORITHM_SPECS.keys())
            raise ValueError(f"不支持的抗量子算法：{algo_clean}（可选：{supported}）")

        alias_clean = alias.strip()
        if not alias_clean:
            raise ValueError("密钥别名不能为空")

        pk_bytes, sk_bytes, _native = self.core.keygen(algo_clean)
        fingerprint = hashlib.sha256(pk_bytes).hexdigest()
        now = datetime.now(timezone.utc)
        key_id = f"key_{uuid.uuid4().hex[:12]}"

        with self.db.session() as sess:
            dup = sess.scalars(select(ManagedKey).where(ManagedKey.alias == alias_clean)).first()
            if dup is not None:
                raise ValueError(f"密钥别名已存在：{alias_clean}")

            key_row = ManagedKey(
                key_id=key_id,
                alias=alias_clean,
                algorithm=algo_clean,
                purpose=purpose.strip() or "general",
                status="ACTIVE",
                current_version=1,
                nist_level=spec.nist_level,
                description=description.strip(),
                created_at=now,
                updated_at=now,
            )
            ver_row = KeyVersion(
                key_id=key_id,
                version=1,
                status="ACTIVE",
                public_key_b64=base64.b64encode(pk_bytes).decode("ascii"),
                secret_key_b64=base64.b64encode(sk_bytes).decode("ascii"),
                pk_bytes=len(pk_bytes),
                sk_bytes=len(sk_bytes),
                fingerprint_sha256=fingerprint,
                created_at=now,
            )
            key_row.versions.append(ver_row)
            sess.add(key_row)
            sess.flush()

            self.append_audit_event(
                action="KEY_CREATE",
                resource_type="kms_key",
                resource_id=key_id,
                detail_zh=f"创建托管密钥 {alias_clean}（算法：{algo_clean}，版本 v1，指纹 {fingerprint[:12]}）",
                actor=actor,
                sess=sess,
            )
            return self._serialize_key(key_row)

    def rotate_key(self, key_id: str, reason: str = "定期策略轮换", actor: str = "sec-admin") -> dict[str, Any]:
        """Rotate an active key to version N+1 while retaining prior versions for decryption."""
        with self.db.session() as sess:
            key_row = sess.scalars(
                select(ManagedKey).options(selectinload(ManagedKey.versions)).where(ManagedKey.key_id == key_id)
            ).first()
            if key_row is None:
                raise KeyError(f"密钥不存在：{key_id}")
            if key_row.status != "ACTIVE":
                raise ValueError(f"密钥 {key_row.alias} 已吊销，禁止轮换")

            old_ver = key_row.current_version
            new_ver = old_ver + 1
            pk_bytes, sk_bytes, _native = self.core.keygen(key_row.algorithm)
            fingerprint = hashlib.sha256(pk_bytes).hexdigest()
            now = datetime.now(timezone.utc)

            for v in key_row.versions:
                if v.status == "ACTIVE":
                    v.status = "RETAINED_FOR_DECRYPT"

            new_ver_row = KeyVersion(
                key_id=key_row.key_id,
                version=new_ver,
                status="ACTIVE",
                public_key_b64=base64.b64encode(pk_bytes).decode("ascii"),
                secret_key_b64=base64.b64encode(sk_bytes).decode("ascii"),
                pk_bytes=len(pk_bytes),
                sk_bytes=len(sk_bytes),
                fingerprint_sha256=fingerprint,
                created_at=now,
            )
            key_row.versions.append(new_ver_row)
            key_row.current_version = new_ver
            key_row.updated_at = now
            sess.flush()

            audit = self.append_audit_event(
                action="KEY_ROTATE",
                resource_type="kms_key",
                resource_id=key_row.key_id,
                detail_zh=f"轮换密钥 {key_row.alias}（v{old_ver} -> v{new_ver}，原因：{reason or '常规轮换'}，旧版本已保留用于历史解密）",
                actor=actor,
                sess=sess,
            )
            return {
                "key": self._serialize_key(key_row),
                "rotated_from_version": old_ver,
                "rotated_to_version": new_ver,
                "audit_entry_hash": audit["entry_hash"],
            }

    def revoke_key(self, key_id: str, reason: str = "主动安全吊销", actor: str = "sec-admin") -> dict[str, Any]:
        """Revoke a managed key so it can no longer be used for new encrypt/sign operations."""
        with self.db.session() as sess:
            key_row = sess.scalars(
                select(ManagedKey).options(selectinload(ManagedKey.versions)).where(ManagedKey.key_id == key_id)
            ).first()
            if key_row is None:
                raise KeyError(f"密钥不存在：{key_id}")

            key_row.status = "REVOKED"
            key_row.updated_at = datetime.now(timezone.utc)
            for v in key_row.versions:
                v.status = "REVOKED"
            sess.flush()

            audit = self.append_audit_event(
                action="KEY_REVOKE",
                resource_type="kms_key",
                resource_id=key_row.key_id,
                detail_zh=f"吊销托管密钥 {key_row.alias}（原因：{reason or '安全吊销'}）",
                actor=actor,
                sess=sess,
            )
            return {
                "key": self._serialize_key(key_row),
                "audit_entry_hash": audit["entry_hash"],
            }

    def resolve_key_material(
        self,
        key_id: str | None = None,
        alias: str | None = None,
        algorithm_prefix: str | None = None,
        version: int | None = None,
        allow_revoked: bool = False,
    ) -> dict[str, Any]:
        """Fetch raw key material (pk, sk, version, algorithm) for gateway operations."""
        with self.db.session() as sess:
            stmt = select(ManagedKey).options(selectinload(ManagedKey.versions))
            if key_id:
                key_row = sess.scalars(stmt.where(ManagedKey.key_id == key_id)).first()
            elif alias:
                key_row = sess.scalars(stmt.where(ManagedKey.alias == alias)).first()
            elif algorithm_prefix:
                rows = sess.scalars(stmt.where(ManagedKey.status == "ACTIVE")).all()
                key_row = next((r for r in rows if r.algorithm.startswith(algorithm_prefix)), None)
            else:
                key_row = sess.scalars(stmt.where(ManagedKey.status == "ACTIVE")).first()

            if key_row is None:
                raise KeyError("未找到匹配的托管密钥")
            if not allow_revoked and key_row.status != "ACTIVE":
                raise ValueError(f"密钥 {key_row.alias} 状态为 {key_row.status}，禁止执行新加密/签名操作")

            target_ver = version if version is not None else key_row.current_version
            ver_row = next((v for v in key_row.versions if v.version == target_ver), None)
            if ver_row is None:
                raise KeyError(f"密钥 {key_row.alias} 不存在版本 v{target_ver}")

            return {
                "key_id": key_row.key_id,
                "alias": key_row.alias,
                "algorithm": key_row.algorithm,
                "status": key_row.status,
                "version": ver_row.version,
                "public_key": base64.b64decode(ver_row.public_key_b64),
                "secret_key": base64.b64decode(ver_row.secret_key_b64),
                "fingerprint_sha256": ver_row.fingerprint_sha256,
            }

    def list_audit_events(self, limit: int = 50) -> list[dict[str, Any]]:
        """List recent hash-chained audit events newest first."""
        bounded = max(1, min(int(limit), 500))
        with self.db.session() as sess:
            rows = sess.scalars(select(AuditLogEntry).order_by(desc(AuditLogEntry.seq)).limit(bounded)).all()
            return [self._serialize_audit(r) for r in rows]

    def verify_audit_chain(self) -> dict[str, Any]:
        """Cryptographically verify the entire SHA-256 hash chain from genesis to head."""
        with self.db.session() as sess:
            rows = sess.scalars(select(AuditLogEntry).order_by(AuditLogEntry.seq)).all()

        expected_prev = GENESIS_HASH
        broken_at: int | None = None
        head_hash = GENESIS_HASH

        for row in rows:
            if row.prev_hash != expected_prev:
                broken_at = row.seq
                break
            recomputed = compute_audit_entry_hash(
                seq=row.seq,
                prev_hash=row.prev_hash,
                timestamp=row.timestamp,
                actor=row.actor,
                action=row.action,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                detail_zh=row.detail_zh,
            )
            if recomputed != row.entry_hash:
                broken_at = row.seq
                break
            expected_prev = row.entry_hash
            head_hash = row.entry_hash

        valid = broken_at is None
        return {
            "valid": valid,
            "entries_checked": len(rows),
            "broken_at_seq": broken_at,
            "genesis_hash": GENESIS_HASH,
            "head_hash": head_hash,
            "verified_at": datetime.now(timezone.utc).isoformat(),
            "message_zh": (
                f"全部 {len(rows)} 条审计日志 SHA-256 哈希链校验完整，未发现篡改"
                if valid
                else f"警告：审计链在第 #{broken_at} 条记录处发生哈希断裂，疑似数据被篡改"
            ),
        }
