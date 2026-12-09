"""3-Tier PQC PKI Certificate Authority with real PQC signing, chain verification & CRL."""

from __future__ import annotations

import base64
import hashlib
import json
import textwrap
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select

from qshield.core.native_bridge import ALGORITHM_SPECS, NativePQCCore
from qshield.db.models import PkiCertificate
from qshield.db.session import DatabaseManager
from qshield.kms.service import KMSService


def _encode_pqc_pem(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    b64 = base64.b64encode(raw).decode("ascii")
    wrapped = "\n".join(textwrap.wrap(b64, 64))
    return f"-----BEGIN QSHIELD PQC CERTIFICATE-----\n{wrapped}\n-----END QSHIELD PQC CERTIFICATE-----"


class PKIService:
    """Issues, verifies, and revokes 3-tier PQC-signed certificate chains."""

    def __init__(self, db: DatabaseManager, core: NativePQCCore, kms: KMSService) -> None:
        self.db = db
        self.core = core
        self.kms = kms

    def seed_default_chain(self) -> None:
        """Seed 3-tier Root CA -> Intermediate CA -> Leaf Service Cert if empty."""
        with self.db.session() as sess:
            existing = sess.scalars(select(PkiCertificate.cert_id).limit(1)).first()
            if existing is not None:
                return

        root = self._create_cert(
            tier="ROOT_CA",
            common_name="QShield Enterprise Root CA G1",
            organization="量盾 QShield 根信任锚中心",
            sans=["root-ca.qshield.enterprise.local"],
            key_algorithm="SLH-DSA-SHAKE-128f",
            issuer_cert_id=None,
            validity_days=3650,
            actor="bootstrap",
        )
        inter = self._create_cert(
            tier="INTERMEDIATE_CA",
            common_name="QShield Cloud Issuance CA G1",
            organization="量盾 QShield 云业务签发中心",
            sans=["issuance-ca.qshield.enterprise.local"],
            key_algorithm="ML-DSA-65",
            issuer_cert_id=root["cert_id"],
            validity_days=1825,
            actor="bootstrap",
        )
        self._create_cert(
            tier="LEAF",
            common_name="api.qshield.enterprise.local",
            organization="量盾核心网关业务群",
            sans=["api.qshield.enterprise.local", "gateway.qshield.local"],
            key_algorithm="ML-DSA-65",
            issuer_cert_id=inter["cert_id"],
            validity_days=365,
            actor="bootstrap",
        )

    @staticmethod
    def _serialize_cert(row: PkiCertificate) -> dict[str, Any]:
        sig_raw = base64.b64decode(row.signature_b64)
        sig_hex = sig_raw.hex()
        sig_preview = f"{sig_hex[:32]}...{sig_hex[-16:]}" if len(sig_hex) > 56 else sig_hex
        return {
            "cert_id": row.cert_id,
            "serial_number": row.serial_number,
            "tier": row.tier,
            "common_name": row.common_name,
            "organization": row.organization,
            "sans": json.loads(row.sans_json),
            "issuer_cert_id": row.issuer_cert_id,
            "issuer_cn": row.issuer_cn,
            "key_algorithm": row.key_algorithm,
            "signature_algorithm": row.signature_algorithm,
            "status": row.status,
            "not_before": row.not_before,
            "not_after": row.not_after,
            "validity_days": row.validity_days,
            "public_key_bytes": row.public_key_bytes,
            "signature_bytes": row.signature_bytes,
            "fingerprint_sha256": row.fingerprint_sha256,
            "signature_hex_preview": sig_preview,
            "pem_block": row.pem_block,
            "created_at": row.created_at.isoformat(),
            "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
        }

    def _create_cert(
        self,
        tier: str,
        common_name: str,
        organization: str,
        sans: list[str],
        key_algorithm: str,
        issuer_cert_id: str | None,
        validity_days: int,
        actor: str = "pki-admin",
    ) -> dict[str, Any]:
        algo = key_algorithm.strip()
        if algo not in ALGORITHM_SPECS:
            raise ValueError(f"不支持的证书密钥算法：{algo}")

        cn_clean = common_name.strip()
        if not cn_clean:
            raise ValueError("证书通用名（CN）不能为空")

        days = max(1, min(int(validity_days), 3650))
        now = datetime.now(timezone.utc)
        not_before = now.isoformat()
        not_after = (now + timedelta(days=days)).isoformat()
        cert_id = f"cert_{uuid.uuid4().hex[:10]}"
        serial_number = uuid.uuid4().hex[:16].upper()

        subj_pk, subj_sk, _native = self.core.keygen(algo)

        with self.db.session() as sess:
            if issuer_cert_id is None:
                if ALGORITHM_SPECS[algo].family != "SIGNATURE":
                    raise ValueError("自签名根 CA 必须使用签名类算法（SLH-DSA 或 ML-DSA）")
                issuer_cn = cn_clean
                sig_algo = algo
                signer_sk = subj_sk
                signer_pk = subj_pk
            else:
                issuer = sess.get(PkiCertificate, issuer_cert_id)
                if issuer is None:
                    raise KeyError(f"签发 CA 证书不存在：{issuer_cert_id}")
                if issuer.status != "VALID":
                    raise ValueError(f"签发 CA {issuer.common_name} 已被吊销，禁止继续签发子证书")
                if ALGORITHM_SPECS[issuer.key_algorithm].family != "SIGNATURE":
                    raise ValueError(f"签发 CA 算法 {issuer.key_algorithm} 不支持签发证书")
                issuer_cn = issuer.common_name
                sig_algo = issuer.key_algorithm
                signer_sk = base64.b64decode(issuer.secret_key_b64)
                signer_pk = base64.b64decode(issuer.public_key_b64)

            tbs_obj = {
                "cert_id": cert_id,
                "serial_number": serial_number,
                "tier": tier,
                "common_name": cn_clean,
                "organization": organization.strip() or "QShield Enterprise",
                "sans": sans,
                "issuer_cert_id": issuer_cert_id,
                "issuer_cn": issuer_cn,
                "key_algorithm": algo,
                "signature_algorithm": sig_algo,
                "not_before": not_before,
                "not_after": not_after,
                "public_key_sha256": hashlib.sha256(subj_pk).hexdigest(),
            }
            tbs_bytes = json.dumps(tbs_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
            sig_bytes, _sig_native = self.core.sign(sig_algo, signer_sk, signer_pk, tbs_bytes)
            fingerprint = hashlib.sha256(tbs_bytes + sig_bytes).hexdigest()

            pem_payload = dict(tbs_obj)
            pem_payload["public_key_bytes"] = len(subj_pk)
            pem_payload["signature_bytes"] = len(sig_bytes)
            pem_payload["fingerprint_sha256"] = fingerprint
            pem_block = _encode_pqc_pem(pem_payload)

            row = PkiCertificate(
                cert_id=cert_id,
                serial_number=serial_number,
                tier=tier,
                common_name=cn_clean,
                organization=tbs_obj["organization"],
                sans_json=json.dumps(sans, ensure_ascii=False),
                issuer_cert_id=issuer_cert_id,
                issuer_cn=issuer_cn,
                key_algorithm=algo,
                signature_algorithm=sig_algo,
                status="VALID",
                not_before=not_before,
                not_after=not_after,
                validity_days=days,
                public_key_b64=base64.b64encode(subj_pk).decode("ascii"),
                secret_key_b64=base64.b64encode(subj_sk).decode("ascii"),
                tbs_json=tbs_bytes.decode("utf-8"),
                signature_b64=base64.b64encode(sig_bytes).decode("ascii"),
                public_key_bytes=len(subj_pk),
                signature_bytes=len(sig_bytes),
                fingerprint_sha256=fingerprint,
                pem_block=pem_block,
                created_at=now,
            )
            sess.add(row)
            sess.flush()

            self.kms.append_audit_event(
                action="PKI_ISSUE",
                resource_type="pki_cert",
                resource_id=cert_id,
                detail_zh=f"签发 {tier} 抗量子证书 CN={cn_clean}（公钥：{algo}，签名：{sig_algo}，序列号 {serial_number}）",
                actor=actor,
                sess=sess,
            )
            return self._serialize_cert(row)

    def list_certificates(self) -> dict[str, Any]:
        """List all persisted PKI certificates ordered by hierarchy tier then creation time."""
        tier_order = {"ROOT_CA": 0, "INTERMEDIATE_CA": 1, "LEAF": 2}
        with self.db.session() as sess:
            rows = sess.scalars(select(PkiCertificate).order_by(PkiCertificate.created_at)).all()
        rows_sorted = sorted(rows, key=lambda r: (tier_order.get(r.tier, 9), r.created_at))
        items = [self._serialize_cert(r) for r in rows_sorted]
        crl_count = sum(1 for item in items if item["status"] == "REVOKED")
        return {"items": items, "total": len(items), "crl_count": crl_count}

    def issue_certificate(
        self,
        common_name: str,
        organization: str = "QShield Enterprise",
        sans: list[str] | None = None,
        key_algorithm: str = "ML-DSA-65",
        issuer_cert_id: str | None = None,
        validity_days: int = 365,
    ) -> dict[str, Any]:
        """Issue a new PQC leaf service certificate under Intermediate CA (or specified CA)."""
        resolved_issuer = issuer_cert_id
        if resolved_issuer is None:
            with self.db.session() as sess:
                inter = sess.scalars(
                    select(PkiCertificate)
                    .where(PkiCertificate.tier == "INTERMEDIATE_CA", PkiCertificate.status == "VALID")
                    .limit(1)
                ).first()
                if inter is None:
                    inter = sess.scalars(
                        select(PkiCertificate)
                        .where(PkiCertificate.tier == "ROOT_CA", PkiCertificate.status == "VALID")
                        .limit(1)
                    ).first()
                if inter is None:
                    raise ValueError("当前无可用的有效签发 CA 证书")
                resolved_issuer = inter.cert_id

        clean_sans = [s.strip() for s in (sans or [common_name]) if s and s.strip()]
        return self._create_cert(
            tier="LEAF",
            common_name=common_name,
            organization=organization,
            sans=clean_sans,
            key_algorithm=key_algorithm,
            issuer_cert_id=resolved_issuer,
            validity_days=validity_days,
        )

    def verify_chain(self, cert_id: str) -> dict[str, Any]:
        """Cryptographically verify the full trust chain from leaf up to Root CA."""
        t0 = time.perf_counter()
        with self.db.session() as sess:
            all_certs = {c.cert_id: c for c in sess.scalars(select(PkiCertificate)).all()}

        if cert_id not in all_certs:
            raise KeyError(f"证书不存在：{cert_id}")

        links: list[dict[str, Any]] = []
        visited: set[str] = set()
        curr_id: str | None = cert_id
        now = datetime.now(timezone.utc)
        chain_valid = True
        revoked_in_chain = False
        failure_reason: str | None = None

        while curr_id is not None and curr_id not in visited:
            visited.add(curr_id)
            cert = all_certs.get(curr_id)
            if cert is None:
                chain_valid = False
                failure_reason = f"信任链中断：找不到上级签发 CA ({curr_id})"
                break

            issuer = cert if cert.issuer_cert_id is None else all_certs.get(cert.issuer_cert_id)
            if issuer is None:
                sig_valid = False
                chain_valid = False
                failure_reason = f"证书 {cert.common_name} 缺少上级签发 CA ({cert.issuer_cert_id})"
            else:
                issuer_pk = base64.b64decode(issuer.public_key_b64)
                sig_bytes = base64.b64decode(cert.signature_b64)
                tbs_bytes = cert.tbs_json.encode("utf-8")
                sig_valid, _native = self.core.verify(cert.signature_algorithm, issuer_pk, tbs_bytes, sig_bytes)

            try:
                nb = datetime.fromisoformat(cert.not_before)
                na = datetime.fromisoformat(cert.not_after)
                window_ok = nb <= now <= na
            except ValueError:
                window_ok = True

            is_revoked = cert.status != "VALID"
            if is_revoked:
                revoked_in_chain = True
            link_ok = sig_valid and window_ok and not is_revoked
            if not link_ok:
                chain_valid = False
                if is_revoked and failure_reason is None:
                    failure_reason = f"证书 {cert.common_name} ({cert.tier}) 已在 CRL 吊销列表中，信任链被拦截"
                elif not sig_valid and failure_reason is None:
                    failure_reason = f"证书 {cert.common_name} 的 {cert.signature_algorithm} 抗量子数字签名核验失败"
                elif not window_ok and failure_reason is None:
                    failure_reason = f"证书 {cert.common_name} 不在有效期内"

            links.append(
                {
                    "cert_id": cert.cert_id,
                    "tier": cert.tier,
                    "common_name": cert.common_name,
                    "issuer_cn": cert.issuer_cn,
                    "signature_algorithm": cert.signature_algorithm,
                    "status": cert.status,
                    "signature_valid": sig_valid,
                    "validity_window_ok": window_ok,
                    "verified": link_ok,
                }
            )
            curr_id = cert.issuer_cert_id

        elapsed_us = (time.perf_counter() - t0) * 1e6
        return {
            "valid": chain_valid,
            "cert_id": cert_id,
            "chain_length": len(links),
            "revoked_in_chain": revoked_in_chain,
            "failure_reason_zh": failure_reason,
            "links": links,
            "elapsed_us": round(elapsed_us, 2),
            "message_zh": (
                f"三级抗量子证书链共 {len(links)} 级全部密码学验签通过，CRL 状态正常"
                if chain_valid
                else (failure_reason or "证书链核验未通过")
            ),
        }

    def revoke_certificate(self, cert_id: str, reason: str = "KEY_COMPROMISE") -> dict[str, Any]:
        """Revoke a certificate and update the CRL."""
        with self.db.session() as sess:
            cert = sess.get(PkiCertificate, cert_id)
            if cert is None:
                raise KeyError(f"证书不存在：{cert_id}")
            cert.status = "REVOKED"
            cert.revoked_at = datetime.now(timezone.utc)
            cert.revoke_reason = reason.strip() or "KEY_COMPROMISE"
            sess.flush()

            revoked_serials = list(
                sess.scalars(select(PkiCertificate.serial_number).where(PkiCertificate.status == "REVOKED")).all()
            )
            audit = self.kms.append_audit_event(
                action="PKI_REVOKE",
                resource_type="pki_cert",
                resource_id=cert_id,
                detail_zh=f"吊销证书 CN={cert.common_name}（序列号 {cert.serial_number}，原因：{cert.revoke_reason}），已同步更新 CRL",
                sess=sess,
            )
            return {
                "cert": self._serialize_cert(cert),
                "crl_serials": revoked_serials,
                "audit_entry_hash": audit["entry_hash"],
            }
