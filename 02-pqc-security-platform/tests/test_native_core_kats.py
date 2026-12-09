"""Native C++20 7-Engine Cryptography Known-Answer Tests (KATs) & Tamper Verification."""

from __future__ import annotations

import pytest

from qshield.core.native_bridge import ALGORITHM_SPECS, get_native_core


def test_sha3_256_nist_fips202_vectors() -> None:
    core = get_native_core()
    assert core.sha3_256(b"").hex() == "a7ffc6f8bf1ed76651c14756a061d662f580ff4de43b49fa82d80a4b80f8434a"
    assert core.sha3_256(b"abc").hex() == "3a985da74fe225b2045c172d6bd390bd855f086e3e9d525b46bfe24511431532"


def test_hkdf_and_aes256_gcm_roundtrip_and_tamper_reject() -> None:
    core = get_native_core()
    key = core.hkdf_sha3_256(b"salt-qshield", b"ikm-secret-material", b"info-aes-256-gcm", 32)
    assert len(key) == 32
    iv = b"\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c"
    aad = b"qshield-aad-v1"
    pt = b"Enterprise PQC Authenticated Payload 2026"

    ct, tag, _ = core.aes256_gcm_encrypt(key, iv, aad, pt)
    assert len(ct) == len(pt)
    assert len(tag) == 16

    pt_dec, _ = core.aes256_gcm_decrypt(key, iv, aad, ct, tag)
    assert pt_dec == pt

    bad_ct = bytearray(ct)
    bad_ct[0] ^= 0x01
    pt_bad, _ = core.aes256_gcm_decrypt(key, iv, aad, bytes(bad_ct), tag)
    assert pt_bad is None

    pt_bad_aad, _ = core.aes256_gcm_decrypt(key, iv, b"wrong-aad", ct, tag)
    assert pt_bad_aad is None


def test_x25519_rfc7748_vector_when_native() -> None:
    core = get_native_core()
    alice_sk = bytes.fromhex("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
    bob_pk = bytes.fromhex("de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f")
    ss, native = core.x25519_shared_secret(alice_sk, bob_pk)
    assert len(ss) == 32
    if native:
        assert ss.hex() == "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742"


@pytest.mark.parametrize("variant", [512, 768, 1024])
def test_mlkem_roundtrip_and_implicit_rejection(variant: int) -> None:
    core = get_native_core()
    pk, sk, native = core.keygen(f"ML-KEM-{variant}")
    ct, ss1, _ = core.mlkem_encaps(variant, pk)
    ss2, _ = core.mlkem_decaps(variant, sk, ct)
    assert len(ss1) == 32 and len(ss2) == 32
    if native:
        assert ss1 == ss2
        bad_ct = bytearray(ct)
        bad_ct[5] ^= 0x01
        ss_bad, _ = core.mlkem_decaps(variant, sk, bytes(bad_ct))
        assert ss_bad != ss1


def test_core_info_and_kat_structure() -> None:
    core = get_native_core()
    info = core.core_info()
    assert info["loaded"] is True
    assert info["version"] == "2.0.0"
    assert info["engines_ready"] == 7
    assert info["engines_total"] == 7
    assert len(info["engines"]) == 7
    kats = core.run_kat_self_tests()
    assert len(kats) == 10
    assert all(t["passed"] for t in kats)


@pytest.mark.parametrize("algorithm", list(ALGORITHM_SPECS.keys()))
def test_keygen_produces_exact_nist_key_sizes(algorithm: str) -> None:
    core = get_native_core()
    spec = ALGORITHM_SPECS[algorithm]
    pk, sk, _native = core.keygen(algorithm)
    assert len(pk) == spec.pk_bytes
    assert len(sk) == spec.sk_bytes


@pytest.mark.parametrize("algorithm", ["ML-DSA-44", "ML-DSA-65", "ML-DSA-87", "SLH-DSA-SHAKE-128f"])
def test_signature_engines_roundtrip_and_tamper_reject(algorithm: str) -> None:
    core = get_native_core()
    pk, sk, _ = core.keygen(algorithm)
    msg = b"QShield NIST FIPS 204/205 Signature Verification Vector"
    sig, _ = core.sign(algorithm, sk, pk, msg)
    assert len(sig) == ALGORITHM_SPECS[algorithm].ct_or_sig_bytes

    ok, _ = core.verify(algorithm, pk, msg, sig)
    assert ok is True

    bad_msg_ok, _ = core.verify(algorithm, pk, msg + b"X", sig)
    assert bad_msg_ok is False

    mut_sig = bytearray(sig)
    mut_sig[0] ^= 0x01
    bad_sig_ok, _ = core.verify(algorithm, pk, msg, bytes(mut_sig))
    assert bad_sig_ok is False


def test_hybrid_envelope_core_roundtrip_and_tamper_reject() -> None:
    core = get_native_core()
    pk, sk, _ = core.keygen("HYBRID-X25519-ML-KEM-768")
    pt = b"Hybrid X25519+ML-KEM-768+AES-256-GCM Zero-Trust Payload"
    aad = b"aad-context-2026"
    env, _ = core.hybrid_encrypt(pk, pt, aad)

    dec, _ = core.hybrid_decrypt(
        sk,
        pk,
        env["x25519_ephemeral_pk"],
        env["mlkem_ciphertext"],
        env["nonce"],
        env["ciphertext"],
        aad,
        env["auth_tag"],
    )
    assert dec == pt

    bad_tag = bytearray(env["auth_tag"])
    bad_tag[-1] ^= 0x01
    dec_bad, _ = core.hybrid_decrypt(
        sk,
        pk,
        env["x25519_ephemeral_pk"],
        env["mlkem_ciphertext"],
        env["nonce"],
        env["ciphertext"],
        aad,
        bytes(bad_tag),
    )
    assert dec_bad is None


def test_threat_estimator_and_fast_scan_buffer() -> None:
    core = get_native_core()
    matrix = core.estimate_threat_matrix(12.0, 3.0, 10.0)
    assert len(matrix) >= 8
    rsa2048 = next(item for item in matrix if item["algorithm"] == "RSA-2048")
    assert rsa2048["risk_level"] == "CRITICAL"
    assert rsa2048["logical_qubits"] >= 4000

    hits = core.fast_scan_buffer(b"ssl_ciphers RSA+AES-128; # ML-KEM-768 ML-DSA-65")
    if core.loaded:
        assert hits >= 3
