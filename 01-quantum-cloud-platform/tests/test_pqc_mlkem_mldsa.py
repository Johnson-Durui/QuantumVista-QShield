"""
Comprehensive verification suite for Phase 6:
- NIST FIPS 203 ML-KEM-512 / ML-KEM-768 / ML-KEM-1024 (NTT exactness, CCA2 FO implicit rejection)
- NIST FIPS 204 ML-DSA-44 / ML-DSA-65 (NTT exactness, Fiat-Shamir-with-Aborts, receipt signing)
- Hybrid QKD + ML-KEM + ML-DSA HKDF-SHA3-256 & Shor Cryptanalytic Resource Estimator
"""

from __future__ import annotations

import hashlib
import random

import pytest

from quantumvista.security.hybrid_qkd_pqc import (
    estimate_quantum_cryptanalysis_resources,
    hkdf_sha3_256,
    run_hybrid_qkd_pqc_session,
)
from quantumvista.security.ml_dsa import (
    D_DROP,
    N_DSA,
    Q_DSA,
    decompose_coeff,
    inv_ntt_dsa,
    make_hint_poly,
    mldsa_keygen,
    mldsa_sign,
    mldsa_verify,
    ntt_dsa,
    poly_mul_ntt_dsa,
    power2round_coeff,
    sign_quantum_job_receipt,
    use_hint_poly,
)
from quantumvista.security.ml_kem import (
    ML_KEM_PARAMS,
    N,
    Q,
    benchmark_mlkem_constant_time_profile,
    byte_decode,
    byte_encode,
    inv_ntt,
    mlkem_decaps,
    mlkem_encaps,
    mlkem_keygen,
    multiply_ntts,
    ntt,
    poly_mul_schoolbook,
    run_mlkem_session_demo,
)


def _schoolbook_dsa(a, b):
    res = [0] * N_DSA
    for i in range(N_DSA):
        ai = a[i]
        for j in range(N_DSA):
            idx = i + j
            if idx < N_DSA:
                res[idx] = (res[idx] + ai * b[j]) % Q_DSA
            else:
                res[idx - N_DSA] = (res[idx - N_DSA] - ai * b[j]) % Q_DSA
    return res


def test_mlkem_ntt_exact_vs_schoolbook():
    rng = random.Random(2026)
    for _ in range(5):
        a = [rng.randrange(Q) for _ in range(N)]
        b = [rng.randrange(Q) for _ in range(N)]
        assert inv_ntt(ntt(a)) == a
        fast_prod = inv_ntt(multiply_ntts(ntt(a), ntt(b)))
        ref_prod = poly_mul_schoolbook(a, b)
        assert fast_prod == ref_prod


def test_mlkem_byte_codec_roundtrip():
    rng = random.Random(101)
    for d in (1, 4, 5, 10, 11, 12):
        mod = Q if d == 12 else (1 << d)
        poly = [rng.randrange(mod) for _ in range(N)]
        encoded = byte_encode(poly, d)
        assert len(encoded) == 32 * d
        assert byte_decode(encoded, d) == poly


@pytest.mark.parametrize(
    "variant,expected_ek,expected_dk,expected_ct",
    [
        ("ML-KEM-512", 800, 1632, 768),
        ("ML-KEM-768", 1184, 2400, 1088),
        ("ML-KEM-1024", 1568, 3168, 1568),
    ],
)
def test_mlkem_all_variants_roundtrip_and_cca2_implicit_rejection(
    variant: str, expected_ek: int, expected_dk: int, expected_ct: int
):
    for trial in range(3):
        seed_base = hashlib.sha3_512(f"{variant}-{trial}".encode()).digest()
        ek, dk = mlkem_keygen(variant, d_seed=seed_base[:32], z_seed=seed_base[32:])
        assert len(ek) == expected_ek
        assert len(dk) == expected_dk

        m = hashlib.sha3_256(seed_base + b"msg").digest()
        k_alice, ct = mlkem_encaps(ek, variant, m_seed=m)
        assert len(ct) == expected_ct
        assert len(k_alice) == 32

        k_bob = mlkem_decaps(dk, ct, variant)
        assert k_bob == k_alice

        # Flip 1 bit in ciphertext -> FO implicit rejection must return deterministic K_bar != K_alice
        ct_tampered = bytearray(ct)
        ct_tampered[(trial * 137) % len(ct)] ^= 0x04
        k_rej_1 = mlkem_decaps(dk, bytes(ct_tampered), variant)
        k_rej_2 = mlkem_decaps(dk, bytes(ct_tampered), variant)
        assert k_rej_1 == k_rej_2
        assert k_rej_1 != k_alice
        assert len(k_rej_1) == 32


def test_mlkem_invalid_ek_modulus_rejected():
    ek, _ = mlkem_keygen("ML-KEM-512", d_seed=bytes(32), z_seed=bytes(32))
    bad_ek = bytearray(ek)
    # Inject 0xFFF (4095 >= 3329) into first 12-bit coefficient
    bad_ek[0] = 0xFF
    bad_ek[1] |= 0x0F
    with pytest.raises(ValueError, match="coefficient >= q"):
        mlkem_encaps(bytes(bad_ek), "ML-KEM-512", m_seed=bytes(32))


def test_mlkem_demo_and_constant_time_profile():
    ok = run_mlkem_session_demo("ML-KEM-768", tamper_ciphertext=False, seed=7)
    assert ok["keys_match"] is True
    assert ok["implicit_rejection_triggered"] is False

    bad = run_mlkem_session_demo("ML-KEM-768", tamper_ciphertext=True, seed=7)
    assert bad["keys_match"] is False
    assert bad["implicit_rejection_triggered"] is True

    prof = benchmark_mlkem_constant_time_profile("ML-KEM-512", iterations=6, seed=99)
    assert prof["constant_time_branchless_fo_verified"] is True
    assert prof["valid_decaps_mean_ms"] > 0.0
    assert prof["tampered_decaps_mean_ms"] > 0.0


def test_mldsa_ntt_and_rounding_identities():
    rng = random.Random(2026)
    a = [rng.randrange(Q_DSA) for _ in range(N_DSA)]
    b = [rng.randrange(Q_DSA) for _ in range(N_DSA)]
    assert inv_ntt_dsa(ntt_dsa(a)) == a
    fast_prod = inv_ntt_dsa(poly_mul_ntt_dsa(ntt_dsa(a), ntt_dsa(b)))
    assert fast_prod == _schoolbook_dsa(a, b)

    # Power2Round and Decompose/Hint identities
    for val in (0, 1, 4096, 4097, 95232, Q_DSA - 1, Q_DSA // 2, 1234567):
        r1, r0 = power2round_coeff(val)
        assert ((r1 << D_DROP) + r0) % Q_DSA == val % Q_DSA

    gamma2 = (Q_DSA - 1) // 88
    r_poly = [rng.randrange(Q_DSA) for _ in range(N_DSA)]
    z_poly = [(rng.randrange(-gamma2 + 1, gamma2)) % Q_DSA for _ in range(N_DSA)]
    hints = make_hint_poly(z_poly, r_poly, gamma2)
    recovered = use_hint_poly(hints, r_poly, gamma2)
    expected = [decompose_coeff((r + z) % Q_DSA, gamma2)[0] for r, z in zip(r_poly, z_poly)]
    assert recovered == expected


@pytest.mark.parametrize("variant", ["ML-DSA-44", "ML-DSA-65"])
def test_mldsa_sign_verify_and_tamper_detection(variant: str):
    seed = hashlib.sha3_256(f"test-{variant}".encode()).digest()
    pk, sk = mldsa_keygen(variant, seed=seed)
    msg = b"QuantumVista QPU Job #4096: Surface Code d=7 LER=0.0042"
    sig, attempts = mldsa_sign(sk, msg, variant=variant, context=b"test-ctx")
    assert attempts >= 1
    assert mldsa_verify(pk, msg, sig, variant=variant, context=b"test-ctx") is True

    # Tampered message must fail
    assert mldsa_verify(pk, msg + b"!", sig, variant=variant, context=b"test-ctx") is False
    # Wrong domain context must fail
    assert mldsa_verify(pk, msg, sig, variant=variant, context=b"wrong-ctx") is False
    # 1-bit signature flip must fail
    bad_sig = bytearray(sig)
    bad_sig[10] ^= 0x01
    assert mldsa_verify(pk, msg, bytes(bad_sig), variant=variant, context=b"test-ctx") is False


def test_mldsa_job_receipt_signing():
    payload = {"job_id": "qv-4001", "backend": "cpp20_avx2_sv", "qubits": 20, "fidelity": 0.9999}
    ok = sign_quantum_job_receipt(payload, variant="ML-DSA-44", seed=12, tamper_receipt=False)
    assert ok["signature_valid"] is True
    bad = sign_quantum_job_receipt(payload, variant="ML-DSA-44", seed=12, tamper_receipt=True)
    assert bad["signature_valid"] is False


def test_hybrid_qkd_pqc_defense_in_depth_and_shor_estimator():
    # 1. Clean honest session -> hybrid key established & exact match
    ok = run_hybrid_qkd_pqc_session(kem_variant="ML-KEM-768", dsa_variant="ML-DSA-44", seed=42)
    assert ok["verdict"] == "HYBRID_KEY_ESTABLISHED"
    assert ok["session_established"] is True
    assert ok["hybrid_key_match"] is True
    assert len(ok["hybrid_key_alice_hex"]) == 64
    assert ok["hybrid_key_alice_hex"] == ok["hybrid_key_bob_hex"]

    # 2. Eve eavesdropping on entanglement channel -> QKD layer aborts
    eve = run_hybrid_qkd_pqc_session(eavesdrop_rate=0.65, seed=42)
    assert eve["verdict"] == "ABORTED_QKD_EAVESDROPPING_OR_PNS"
    assert eve["session_established"] is False

    # 3. PNS optical attack -> Decoy-BB84 catches & aborts
    pns = run_hybrid_qkd_pqc_session(pns_attack_active=True, seed=42)
    assert pns["verdict"] == "ABORTED_QKD_EAVESDROPPING_OR_PNS"
    assert pns["qkd_layer"]["pns_attack_detected"] is True

    # 4. MITM public-key forgery -> ML-DSA catches & aborts
    mitm = run_hybrid_qkd_pqc_session(tamper_signature=True, seed=42)
    assert mitm["verdict"] == "ABORTED_MITM_SIGNATURE_INVALID"
    assert mitm["pqc_auth_layer"]["signature_valid"] is False

    # 5. ML-KEM ciphertext tamper -> FO implicit rejection catches & aborts
    ct_bad = run_hybrid_qkd_pqc_session(tamper_ciphertext=True, seed=42)
    assert ct_bad["verdict"] == "ABORTED_MLKEM_CIPHERTEXT_TAMPERED"
    assert ct_bad["pqc_kem_layer"]["implicit_rejection_triggered"] is True
    assert ct_bad["hybrid_key_match"] is False

    # 6. HKDF determinism check
    k1 = hkdf_sha3_256(b"ikm", b"salt", b"info", 32)
    k2 = hkdf_sha3_256(b"ikm", b"salt", b"info", 32)
    assert k1 == k2 and len(k1) == 32

    # 7. Shor cryptanalytic resource estimator sanity check
    res = estimate_quantum_cryptanalysis_resources(physical_error_rate=1e-3, surface_cycle_us=1.0)
    by_name = {row["scheme"]: row for row in res["schemes"]}
    assert by_name["RSA-2048"]["quantum_safe"] is False
    assert 5.0 <= by_name["RSA-2048"]["physical_qubits_millions"] <= 40.0
    assert by_name["ML-KEM-768 (FIPS 203)"]["quantum_safe"] is True
    assert by_name["ML-DSA-44 (FIPS 204)"]["quantum_safe"] is True
    assert by_name["Hybrid QKD + ML-KEM-768"]["quantum_safe"] is True
