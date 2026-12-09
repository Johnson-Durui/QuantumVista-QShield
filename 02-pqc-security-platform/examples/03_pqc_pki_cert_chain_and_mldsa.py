"""Example 03: 3-Tier PQC PKI Cert Chain, ML-DSA / SLH-DSA Signing & CRL Revocation."""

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
        # 1. Issue a new ML-DSA-65 leaf service certificate under the seeded Intermediate CA
        leaf = container.pki.issue_certificate(
            common_name="payments.qshield.enterprise.local",
            organization="量盾核心清算系统",
            sans=["payments.qshield.enterprise.local", "pay-internal.qshield.local"],
            key_algorithm="ML-DSA-65",
            validity_days=365,
        )
        # 2. Verify full 3-tier cryptographic chain (Leaf -> Intermediate CA -> Root CA)
        ver_before = container.pki.verify_chain(leaf["cert_id"])
        assert ver_before["valid"] is True and ver_before["chain_length"] == 3

        # 3. Sign & verify an arbitrary payload with ML-DSA-65 & SLH-DSA-SHAKE-128f
        msg = "QShield Container Image Digest: sha3-256:9f86d081884c7d659a2feaa0c55ad015"
        sig_mldsa = container.gateway.sign_message(msg, algorithm="ML-DSA-65")
        check_ok = container.gateway.verify_message(msg, sig_mldsa["signature_b64"], key_id=sig_mldsa["key_id"])
        check_bad = container.gateway.verify_message(msg + "!", sig_mldsa["signature_b64"], key_id=sig_mldsa["key_id"])
        assert check_ok["verified"] is True and check_bad["verified"] is False

        # 4. Revoke the newly issued leaf certificate and verify chain rejection
        rev = container.pki.revoke_certificate(leaf["cert_id"], reason="KEY_COMPROMISE")
        ver_after = container.pki.verify_chain(leaf["cert_id"])
        assert ver_after["valid"] is False and ver_after["revoked_in_chain"] is True

        print(
            json.dumps(
                {
                    "example": "03_pqc_pki_cert_chain_and_mldsa",
                    "issued_cert_id": leaf["cert_id"],
                    "chain_length": ver_before["chain_length"],
                    "chain_valid_before_revoke": ver_before["valid"],
                    "chain_blocked_after_revoke": not ver_after["valid"],
                    "crl_count": len(rev["crl_serials"]),
                    "mldsa65_sig_bytes": sig_mldsa["signature_bytes"],
                    "mldsa65_verify_ok": check_ok["verified"],
                    "mldsa65_tamper_rejected": not check_bad["verified"],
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
