"""Tests for PQC KMS lifecycle (seed, create, rotate, revoke) & SHA-256 hash-chained audit ledger."""

from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy import select

from qshield.db.models import AuditLogEntry
from tests.conftest import InProcessASGIClient


def test_seeded_enterprise_keys_present(client: InProcessASGIClient) -> None:
    resp = client.get("/api/v1/kms/keys")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 4
    aliases = {item["alias"] for item in data["items"]}
    assert {
        "prod-api-hybrid-kem",
        "release-artifact-mldsa65",
        "root-ca-slhdsa128f",
        "archive-vault-mlkem1024",
    }.issubset(aliases)
    for item in data["items"]:
        assert item["status"] == "ACTIVE"
        assert item["current_version"] == 1
        assert len(item["fingerprint_sha256"]) == 64
        assert len(item["public_key_hex"]) == item["pk_bytes"] * 2


def test_create_rotate_and_revoke_key_lifecycle(client: InProcessASGIClient) -> None:
    # Create
    create_resp = client.post(
        "/api/v1/kms/keys",
        json={
            "alias": "billing-mldsa44",
            "algorithm": "ML-DSA-44",
            "purpose": "invoice_signing",
            "description": "账单签章密钥",
        },
    )
    assert create_resp.status_code == 200
    created = create_resp.json()
    key_id = created["key_id"]
    fp_v1 = created["fingerprint_sha256"]
    assert created["current_version"] == 1
    assert created["pk_bytes"] == 1312

    # Duplicate alias rejected
    dup_resp = client.post(
        "/api/v1/kms/keys",
        json={"alias": "billing-mldsa44", "algorithm": "ML-DSA-44"},
    )
    assert dup_resp.status_code == 400

    # Unsupported algorithm rejected
    bad_algo = client.post(
        "/api/v1/kms/keys",
        json={"alias": "bad-rsa", "algorithm": "RSA-1024"},
    )
    assert bad_algo.status_code == 400

    # Rotate v1 -> v2 (retains v1, changes fingerprint)
    rot_resp = client.post(f"/api/v1/kms/keys/{key_id}/rotate", json={"reason": "季度轮换"})
    assert rot_resp.status_code == 200
    rot_body = rot_resp.json()
    assert rot_body["rotated_from_version"] == 1
    assert rot_body["rotated_to_version"] == 2
    assert rot_body["key"]["versions_count"] == 2
    assert rot_body["key"]["fingerprint_sha256"] != fp_v1
    assert rot_body["key"]["versions"][0]["status"] == "RETAINED_FOR_DECRYPT"
    assert rot_body["key"]["versions"][1]["status"] == "ACTIVE"

    # Revoke
    rev_resp = client.post(f"/api/v1/kms/keys/{key_id}/revoke", json={"reason": "业务下线"})
    assert rev_resp.status_code == 200
    assert rev_resp.json()["key"]["status"] == "REVOKED"

    # Rotating a revoked key is rejected
    rot_after_rev = client.post(f"/api/v1/kms/keys/{key_id}/rotate", json={"reason": "禁止"})
    assert rot_after_rev.status_code == 400


def test_kms_audit_hash_chain_verification_and_tamper_detection(
    client: InProcessASGIClient,
    isolated_app: FastAPI,
) -> None:
    # Verify chain intact initially
    audit_resp = client.get("/api/v1/kms/audit?limit=30")
    assert audit_resp.status_code == 200
    assert audit_resp.json()["chain_valid"] is True
    assert len(audit_resp.json()["items"]) >= 4

    verify_ok = client.get("/api/v1/kms/audit/verify")
    assert verify_ok.status_code == 200
    vdata = verify_ok.json()
    assert vdata["valid"] is True
    assert vdata["broken_at_seq"] is None
    assert vdata["entries_checked"] >= 4
    assert len(vdata["head_hash"]) == 64

    # Simulate direct database tampering on audit entry #2 -> verify MUST catch it!
    db = isolated_app.state.container.db
    with db.session() as sess:
        entry = sess.scalars(select(AuditLogEntry).where(AuditLogEntry.seq == 2)).first()
        assert entry is not None
        entry.detail_zh = "【恶意篡改审计记录】"

    verify_tampered = client.get("/api/v1/kms/audit/verify")
    assert verify_tampered.status_code == 200
    tdata = verify_tampered.json()
    assert tdata["valid"] is False
    assert tdata["broken_at_seq"] == 2
