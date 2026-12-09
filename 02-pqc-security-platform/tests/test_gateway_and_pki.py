"""Tests for Hybrid Encryption Gateway, ML-DSA / SLH-DSA Sign/Verify, TLS 1.3 & 3-Tier PQC PKI."""

from __future__ import annotations

import base64

import pytest

from tests.conftest import InProcessASGIClient


def test_hybrid_envelope_encrypt_decrypt_and_rotation_compatibility(client: InProcessASGIClient) -> None:
    plaintext = '{"transfer":"CNY-500000","memo":"抗量子混合信封实测"}'
    aad = "service=treasury|tier=L0"

    enc_resp = client.post("/api/v1/gateway/envelope/encrypt", json={"plaintext": plaintext, "aad": aad})
    assert enc_resp.status_code == 200
    enc = enc_resp.json()
    assert enc["byte_breakdown"]["x25519_pk_bytes"] == 32
    assert enc["byte_breakdown"]["mlkem_ct_bytes"] == 1088
    assert enc["byte_breakdown"]["nonce_bytes"] == 12
    assert enc["byte_breakdown"]["auth_tag_bytes"] == 16

    # Rotate the hybrid key v1 -> v2
    rot = client.post(f"/api/v1/kms/keys/{enc['key_id']}/rotate", json={"reason": "轮换兼容性验证"})
    assert rot.status_code == 200
    assert rot.json()["rotated_to_version"] == 2

    # Decrypting v1 envelope using preserved v1 material MUST still succeed!
    dec_resp = client.post(
        "/api/v1/gateway/envelope/decrypt",
        json={
            "key_id": enc["key_id"],
            "key_version": enc["key_version"],
            "aad": aad,
            "envelope": enc["envelope"],
        },
    )
    assert dec_resp.status_code == 200
    dec = dec_resp.json()
    assert dec["verified"] is True
    assert dec["authenticated"] is True
    assert dec["plaintext"] == plaintext


@pytest.mark.parametrize("tamper_target", ["ciphertext", "mlkem_ct", "auth_tag", "aad", "x25519_pk"])
def test_hybrid_envelope_rejects_1byte_tamper(client: InProcessASGIClient, tamper_target: str) -> None:
    enc = client.post(
        "/api/v1/gateway/envelope/encrypt",
        json={"plaintext": "Top-Secret Treasury Payload 2026", "aad": "header-v1"},
    ).json()

    resp = client.post(
        "/api/v1/gateway/envelope/decrypt",
        json={
            "key_id": enc["key_id"],
            "key_version": enc["key_version"],
            "aad": "header-v1",
            "envelope": enc["envelope"],
            "tamper_byte_index": 0,
            "tamper_target": tamper_target,
        },
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["verified"] is False
    assert body["authenticated"] is False


def test_hybrid_envelope_rejects_raw_modified_ciphertext_and_wrong_aad(client: InProcessASGIClient) -> None:
    enc = client.post(
        "/api/v1/gateway/envelope/encrypt",
        json={"plaintext": "Sensitive Enterprise Payload", "aad": "ctx=A"},
    ).json()

    # Wrong AAD without tamper_byte_index
    wrong_aad = client.post(
        "/api/v1/gateway/envelope/decrypt",
        json={
            "key_id": enc["key_id"],
            "key_version": enc["key_version"],
            "aad": "ctx=B",
            "envelope": enc["envelope"],
        },
    )
    assert wrong_aad.status_code == 400
    assert wrong_aad.json()["verified"] is False

    # Manually flip 1 bit in raw ciphertext_b64
    raw_ct = bytearray(base64.b64decode(enc["envelope"]["ciphertext_b64"]))
    raw_ct[0] ^= 0x01
    mutated = dict(enc["envelope"])
    mutated["ciphertext_b64"] = base64.b64encode(bytes(raw_ct)).decode("ascii")
    mut_resp = client.post(
        "/api/v1/gateway/envelope/decrypt",
        json={
            "key_id": enc["key_id"],
            "key_version": enc["key_version"],
            "aad": "ctx=A",
            "envelope": mutated,
        },
    )
    assert mut_resp.status_code == 400
    assert mut_resp.json()["verified"] is False


@pytest.mark.parametrize("algorithm", ["ML-DSA-44", "ML-DSA-65", "ML-DSA-87", "SLH-DSA-SHAKE-128f"])
def test_pqc_sign_verify_and_tamper_reject(client: InProcessASGIClient, algorithm: str) -> None:
    msg = f"Enterprise Release Manifest signed by {algorithm}"
    sign_resp = client.post("/api/v1/gateway/sign", json={"message": msg, "algorithm": algorithm})
    assert sign_resp.status_code == 200
    signed = sign_resp.json()
    assert signed["algorithm"] == algorithm
    assert signed["signature_bytes"] > 1000

    # Valid verify by key_id
    v_ok = client.post(
        "/api/v1/gateway/verify",
        json={"message": msg, "signature_b64": signed["signature_b64"], "key_id": signed["key_id"]},
    )
    assert v_ok.status_code == 200
    assert v_ok.json()["verified"] is True

    # Valid verify by raw public_key_hex
    v_pk = client.post(
        "/api/v1/gateway/verify",
        json={
            "message": msg,
            "signature_b64": signed["signature_b64"],
            "public_key_hex": signed["public_key_hex"],
            "algorithm": algorithm,
        },
    )
    assert v_pk.status_code == 200
    assert v_pk.json()["verified"] is True

    # 1-char message tamper -> MUST fail
    v_bad_msg = client.post(
        "/api/v1/gateway/verify",
        json={"message": msg + " ", "signature_b64": signed["signature_b64"], "key_id": signed["key_id"]},
    )
    assert v_bad_msg.status_code == 200
    assert v_bad_msg.json()["verified"] is False

    # 1-bit signature tamper -> MUST fail
    sig_raw = bytearray(base64.b64decode(signed["signature_b64"]))
    sig_raw[10] ^= 0x80
    v_bad_sig = client.post(
        "/api/v1/gateway/verify",
        json={
            "message": msg,
            "signature_b64": base64.b64encode(bytes(sig_raw)).decode("ascii"),
            "key_id": signed["key_id"],
        },
    )
    assert v_bad_sig.status_code == 200
    assert v_bad_sig.json()["verified"] is False


def test_tls_handshake_analyzer(client: InProcessASGIClient) -> None:
    resp = client.post("/api/v1/gateway/tls-handshake", json={"iterations": 20, "mtu_bytes": 1500})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["profiles"]) == 3
    classical = body["profiles"][0]
    hybrid768 = body["profiles"][1]
    assert classical["quantum_safe"] is False
    assert hybrid768["quantum_safe"] is True
    assert hybrid768["total_handshake_bytes"] > classical["total_handshake_bytes"]
    assert hybrid768["steps_us"]["total_crypto_us"] > 0.0


def test_pki_3tier_chain_issue_verify_and_crl_revocation(client: InProcessASGIClient) -> None:
    # Seeded 3-tier chain present
    certs_resp = client.get("/api/v1/pki/certs")
    assert certs_resp.status_code == 200
    certs = certs_resp.json()["items"]
    assert len(certs) == 3
    tiers = [c["tier"] for c in certs]
    assert tiers == ["ROOT_CA", "INTERMEDIATE_CA", "LEAF"]

    # Seeded leaf verifies cleanly
    seeded_leaf = certs[2]
    v_seed = client.post("/api/v1/pki/verify-chain", json={"cert_id": seeded_leaf["cert_id"]})
    assert v_seed.status_code == 200
    assert v_seed.json()["valid"] is True
    assert v_seed.json()["chain_length"] == 3

    # Issue a new leaf cert
    issued_resp = client.post(
        "/api/v1/pki/issue",
        json={
            "common_name": "ledger.qshield.enterprise.local",
            "organization": "量盾账务中心",
            "sans": ["ledger.qshield.enterprise.local", "ledger-dr.qshield.local"],
            "key_algorithm": "ML-DSA-44",
            "validity_days": 180,
        },
    )
    assert issued_resp.status_code == 200
    issued = issued_resp.json()
    assert issued["tier"] == "LEAF"
    assert "BEGIN QSHIELD PQC CERTIFICATE" in issued["pem_block"]

    # Verify newly issued chain -> valid
    v_new = client.post("/api/v1/pki/verify-chain", json={"cert_id": issued["cert_id"]})
    assert v_new.status_code == 200
    assert v_new.json()["valid"] is True

    # Revoke newly issued cert -> verification MUST fail
    rev = client.post(f"/api/v1/pki/certs/{issued['cert_id']}/revoke", json={"reason": "KEY_COMPROMISE"})
    assert rev.status_code == 200
    assert issued["serial_number"] in rev.json()["crl_serials"]

    v_revoked = client.post("/api/v1/pki/verify-chain", json={"cert_id": issued["cert_id"]})
    assert v_revoked.status_code == 200
    assert v_revoked.json()["valid"] is False
    assert v_revoked.json()["revoked_in_chain"] is True

    # Revoking Intermediate CA blocks even previously valid seeded leaf cert!
    inter_ca = certs[1]
    client.post(f"/api/v1/pki/certs/{inter_ca['cert_id']}/revoke", json={"reason": "CA_COMPROMISE"})
    v_cascade = client.post("/api/v1/pki/verify-chain", json={"cert_id": seeded_leaf["cert_id"]})
    assert v_cascade.status_code == 200
    assert v_cascade.json()["valid"] is False
    assert v_cascade.json()["revoked_in_chain"] is True
