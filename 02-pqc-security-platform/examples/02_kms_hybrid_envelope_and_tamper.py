"""Example 02: KMS Rotation, Hybrid X25519+ML-KEM-768+AES-256-GCM Envelope & Tamper Rejection."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qshield.config import QShieldSettings
from qshield.server.app import build_container


def main() -> int:
    cfg = QShieldSettings(db_url="sqlite:///:memory:", workspace_root=ROOT, auto_seed=True)
    container = build_container(cfg)
    try:
        # 1. Create a fresh Hybrid KEM key & encrypt sensitive payload under v1
        key = container.kms.create_key(
            alias="ex02-payment-hybrid-kem",
            algorithm="HYBRID-X25519-ML-KEM-768",
            purpose="envelope_encryption",
            description="示例支付核心混合加密主密钥",
        )
        secret_payload = '{"account":"6228480019283746","amount_cny":985000.00,"memo":"抗量子跨行清算"}'
        aad = "tenant=clearing-hub|region=cn-east"

        enc = container.gateway.envelope_encrypt(plaintext=secret_payload, aad=aad, key_id=key["key_id"])
        assert enc["key_version"] == 1

        # 2. Rotate key to v2 — verify historical v1 ciphertext still decrypts cleanly!
        rot = container.kms.rotate_key(key["key_id"], reason="季度密钥轮换演练")
        assert rot["rotated_to_version"] == 2

        ok_dec, dec = container.gateway.envelope_decrypt(
            key_id=key["key_id"],
            key_version=1,
            aad=aad,
            envelope=enc["envelope"],
        )
        assert ok_dec and dec["verified"] and dec["plaintext"] == secret_payload

        # 3. Flip 1 byte of ciphertext & 1 byte of ML-KEM CT -> MUST reject authentication!
        ok_bad_ct, bad_ct = container.gateway.envelope_decrypt(
            key_id=key["key_id"],
            key_version=1,
            aad=aad,
            envelope=enc["envelope"],
            tamper_byte_index=3,
            tamper_target="ciphertext",
        )
        ok_bad_kem, bad_kem = container.gateway.envelope_decrypt(
            key_id=key["key_id"],
            key_version=1,
            aad=aad,
            envelope=enc["envelope"],
            tamper_byte_index=7,
            tamper_target="mlkem_ct",
        )
        assert not ok_bad_ct and not bad_ct["verified"]
        assert not ok_bad_kem and not bad_kem["verified"]

        # 4. Verify SHA-256 tamper-evident audit hash chain
        chain = container.kms.verify_audit_chain()
        assert chain["valid"] is True

        print(
            json.dumps(
                {
                    "example": "02_kms_hybrid_envelope_and_tamper",
                    "native_cpp20": enc["native_cpp20"],
                    "key_rotated_to_version": rot["rotated_to_version"],
                    "historical_v1_decrypt_verified": dec["verified"],
                    "ciphertext_tamper_rejected": not bad_ct["verified"],
                    "mlkem_ct_tamper_rejected": not bad_kem["verified"],
                    "audit_chain_valid": chain["valid"],
                    "audit_entries": chain["entries_checked"],
                    "status": "PASS",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    finally:
        container.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
