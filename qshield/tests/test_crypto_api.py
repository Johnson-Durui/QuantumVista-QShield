"""Behaviour of the public interface beyond the official vectors: errors are errors."""

import pytest

from qshield import crypto


def test_ml_kem_round_trip_and_implicit_rejection():
    ek, dk = crypto.mlkem_keygen(768)
    ct, k = crypto.mlkem_encaps(768, ek)
    assert crypto.mlkem_decaps(768, dk, ct) == k
    bad = bytes([ct[0] ^ 1]) + ct[1:]
    assert crypto.mlkem_decaps(768, dk, bad) != k  # FO transform: a different, pseudo-random key


def test_ml_kem_refuses_a_private_key_with_a_wrong_stored_hash():
    ek, dk = crypto.mlkem_keygen(512)
    ct, _ = crypto.mlkem_encaps(512, ek)
    corrupted = bytearray(dk)
    corrupted[768 * 2 + 32] ^= 1  # inside H(ek) of ML-KEM-512 (k = 2)
    with pytest.raises(crypto.InvalidKey):
        crypto.mlkem_decaps(512, bytes(corrupted), ct)
    assert not crypto.mlkem_check_dk(512, bytes(corrupted))


def test_ml_kem_refuses_an_encapsulation_key_with_coefficients_out_of_range():
    ek, _ = crypto.mlkem_keygen(768)
    bad = b"\xff\xff" + ek[2:]  # first coefficient 0xfff >= q
    with pytest.raises(crypto.InvalidKey):
        crypto.mlkem_encaps(768, bad)


def test_wrong_lengths_raise_instead_of_returning_something():
    with pytest.raises(ValueError):
        crypto.mlkem_encaps(768, b"\x00" * 100)
    with pytest.raises(ValueError):
        crypto.mldsa_sign(65, b"\x00" * 10, b"msg")
    with pytest.raises(ValueError):
        crypto.aes256_gcm_encrypt(b"short", bytes(12), b"", b"x")


def test_ml_dsa_context_and_prehash_change_the_signature():
    pk, sk = crypto.mldsa_keygen(44)
    sig = crypto.mldsa_sign(44, sk, b"hello", context=b"ctx", deterministic=True)
    assert crypto.mldsa_verify(44, pk, b"hello", sig, context=b"ctx")
    assert not crypto.mldsa_verify(44, pk, b"hello", sig)  # other context
    ph = crypto.mldsa_sign(44, sk, b"hello", mode="prehash", prehash="SHA2-256", deterministic=True)
    assert crypto.mldsa_verify(44, pk, b"hello", ph, mode="prehash", prehash="SHA2-256")
    assert not crypto.mldsa_verify(44, pk, b"hello", ph)
    with pytest.raises(ValueError):
        crypto.mldsa_sign(44, sk, b"x", context=bytes(256))


def test_ml_dsa_refuses_a_private_key_with_s1_out_of_range():
    _, sk = crypto.mldsa_keygen(44)
    bad = bytearray(sk)
    bad[128] = 0xFF  # first packed coefficients of s1 (3 bits each, eta = 2): 7 > 2*eta
    with pytest.raises(crypto.InvalidKey):
        crypto.mldsa_sign(44, bytes(bad), b"msg")


def test_one_flipped_bit_breaks_every_signature_scheme():
    pk, sk = crypto.mldsa_keygen(65)
    sig = crypto.mldsa_sign(65, sk, b"message")
    assert crypto.mldsa_verify(65, pk, b"message", sig)
    for i in (0, len(sig) // 2, len(sig) - 1):
        bad = bytearray(sig)
        bad[i] ^= 1
        assert not crypto.mldsa_verify(65, pk, b"message", bytes(bad))
    spk, ssk = crypto.slhdsa_keygen("SLH-DSA-SHAKE-128f")
    s2 = crypto.slhdsa_sign("SLH-DSA-SHAKE-128f", ssk, b"m")
    assert crypto.slhdsa_verify("SLH-DSA-SHAKE-128f", spk, b"m", s2)
    assert not crypto.slhdsa_verify("SLH-DSA-SHAKE-128f", spk, b"m", s2[:-1] + bytes([s2[-1] ^ 1]))


def test_slh_dsa_refuses_opt_rand_of_the_wrong_length():
    _, sk = crypto.slhdsa_keygen("SLH-DSA-SHA2-128f")
    with pytest.raises(ValueError):
        crypto.slhdsa_sign("SLH-DSA-SHA2-128f", sk, b"m", opt_rand=b"short")


def test_envelope_detects_any_change():
    pk, sk = crypto.envelope_keygen()
    env = crypto.envelope_encrypt(pk, b"payroll", b"header")
    assert crypto.envelope_decrypt(sk, env, b"header") == b"payroll"
    for field in ("ephemeral_public_key", "mlkem_ciphertext", "nonce", "tag", "ciphertext"):
        value = bytearray(getattr(env, field))
        value[0] ^= 1
        changed = crypto.Envelope(**{**env.__dict__, field: bytes(value)})
        with pytest.raises(crypto.AuthenticationFailed):
            crypto.envelope_decrypt(sk, changed, b"header")
    with pytest.raises(crypto.AuthenticationFailed):
        crypto.envelope_decrypt(sk, env, b"other header")


def test_x25519_rejects_low_order_points():
    sk, _ = crypto.x25519_keygen()
    with pytest.raises(crypto.CryptoError):
        crypto.x25519(sk, bytes(32))


def test_der_encoding_of_extreme_values_is_correct():
    """qs_ecdsa_sig_to_der used to write past its buffers for values with the top bit set."""
    for r, s in ((b"\xff" * 32, b"\x80" + bytes(31)), (bytes(31) + b"\x01", b"\x7f" * 32)):
        der = crypto.ecdsa_sig_to_der(r + s)
        assert der[0] == 0x30 and der[1] == len(der) - 2 <= 70
        rl = der[3]
        r_enc = der[4:4 + rl]
        assert int.from_bytes(r_enc, "big") == int.from_bytes(r, "big")
        assert r_enc[0] & 0x80 == 0


def test_randomness_is_fresh():
    assert crypto.random_bytes(32) != crypto.random_bytes(32)
    assert crypto.mlkem_keygen(512)[0] != crypto.mlkem_keygen(512)[0]
