"""Python interface to the QShield native library.

Every function either returns the real result computed by the C++ code or
raises. Lengths are checked before the call; the library checks them again.
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
from typing import Optional

from .native import AuthenticationFailed, CryptoError, InvalidKey, check, load

__all__ = [
    "HASHES", "SLH_DSA_SETS", "AuthenticationFailed", "CryptoError", "InvalidKey",
    "random_bytes", "hash", "sha3_256", "sha3_512", "shake128", "shake256", "sha256", "sha256d",
    "ripemd160", "hash160", "hmac_sha3_256", "hmac_sha256", "hkdf_sha3_256",
    "aes256_gcm_encrypt", "aes256_gcm_decrypt", "x25519_keygen", "x25519",
    "mlkem_sizes", "mlkem_keygen", "mlkem_encaps", "mlkem_decaps", "mlkem_check_ek", "mlkem_check_dk",
    "mldsa_sizes", "mldsa_keygen", "mldsa_sign", "mldsa_verify",
    "slhdsa_sizes", "slhdsa_keygen", "slhdsa_sign", "slhdsa_verify",
    "Envelope", "envelope_keygen", "envelope_encrypt", "envelope_decrypt",
]

HASHES = {
    "SHA2-224": 1, "SHA2-256": 2, "SHA2-384": 3, "SHA2-512": 4, "SHA2-512/224": 5, "SHA2-512/256": 6,
    "SHA3-224": 7, "SHA3-256": 8, "SHA3-384": 9, "SHA3-512": 10, "SHAKE-128": 11, "SHAKE-256": 12,
}
_DIGEST = {1: 28, 2: 32, 3: 48, 4: 64, 5: 28, 6: 32, 7: 28, 8: 32, 9: 48, 10: 64}

SLH_DSA_SETS = {
    "SLH-DSA-SHAKE-128s": 1281, "SLH-DSA-SHAKE-128f": 1280,
    "SLH-DSA-SHAKE-192s": 1921, "SLH-DSA-SHAKE-192f": 1920,
    "SLH-DSA-SHAKE-256s": 2561, "SLH-DSA-SHAKE-256f": 2560,
    "SLH-DSA-SHA2-128s": 11281, "SLH-DSA-SHA2-128f": 11280,
    "SLH-DSA-SHA2-192s": 11921, "SLH-DSA-SHA2-192f": 11920,
    "SLH-DSA-SHA2-256s": 12561, "SLH-DSA-SHA2-256f": 12560,
}

MODES = {"pure": 0, "prehash": 1, "internal": 2, "external_mu": 3}


def _need(name: str, value: bytes, length: int) -> None:
    if not isinstance(value, (bytes, bytearray)) or len(value) != length:
        got = len(value) if isinstance(value, (bytes, bytearray)) else type(value).__name__
        raise ValueError(f"{name} must be {length} bytes, got {got}")


def _bytes(name: str, value) -> bytes:
    if not isinstance(value, (bytes, bytearray)):
        raise TypeError(f"{name} must be bytes")
    return bytes(value)


# ---------------------------------------------------------------- hashing ---

def random_bytes(n: int) -> bytes:
    out = ctypes.create_string_buffer(max(1, n))
    check(load().qs_random_bytes(out, n), "random_bytes")
    return out.raw[:n]


def hash(alg: str, data: bytes, out_len: Optional[int] = None) -> bytes:  # noqa: A001 - mirrors the C name
    if alg not in HASHES:
        raise ValueError(f"unknown hash {alg!r}; choose from {', '.join(HASHES)}")
    code = HASHES[alg]
    n = _DIGEST.get(code, out_len)
    if n is None:
        raise ValueError(f"{alg} needs an output length")
    if code in _DIGEST and out_len not in (None, n):
        raise ValueError(f"{alg} has a fixed output of {n} bytes")
    data = _bytes("data", data)
    out = ctypes.create_string_buffer(max(1, n))
    check(load().qs_hash(code, data, len(data), out, n), "hash")
    return out.raw[:n]


def hash_bits(alg: str, data: bytes, n_bits: int, out_bits: Optional[int] = None) -> bytes:
    """Hash the first n_bits bits of data. FIPS 180-4 and FIPS 202 define their functions on bit
    strings: the bits of a partial last byte are its high bits for SHA-2, its low bits for SHA-3
    and SHAKE. SHAKE may also stop in the middle of an output byte."""
    if alg not in HASHES:
        raise ValueError(f"unknown hash {alg!r}; choose from {', '.join(HASHES)}")
    code, data = HASHES[alg], _bytes("data", data)
    if not 0 <= n_bits <= 8 * len(data):
        raise ValueError(f"{n_bits} bits asked for, data has {8 * len(data)}")
    want = 8 * _DIGEST[code] if code in _DIGEST else out_bits
    if want is None or want < 0 or out_bits not in (None, want):
        raise ValueError(f"{alg} needs an output length" if code not in _DIGEST else f"{alg} has a fixed output of {want} bits")
    n = (want + 7) // 8
    out = ctypes.create_string_buffer(max(1, n))
    check(load().qs_hash_bits(code, data, n_bits, out, want), "hash_bits")
    return out.raw[:n]


def sha3_256(data: bytes) -> bytes:
    return hash("SHA3-256", data)


def sha3_512(data: bytes) -> bytes:
    return hash("SHA3-512", data)


def shake128(data: bytes, n: int) -> bytes:
    return hash("SHAKE-128", data, n)


def shake256(data: bytes, n: int) -> bytes:
    return hash("SHAKE-256", data, n)


def sha256(data: bytes) -> bytes:
    return hash("SHA2-256", data)


def sha256d(data: bytes) -> bytes:
    data = _bytes("data", data)
    out = ctypes.create_string_buffer(32)
    check(load().qs_sha256d(data, len(data), out), "sha256d")
    return out.raw


def ripemd160(data: bytes) -> bytes:
    data = _bytes("data", data)
    out = ctypes.create_string_buffer(20)
    check(load().qs_ripemd160(data, len(data), out), "ripemd160")
    return out.raw


def hash160(data: bytes) -> bytes:
    data = _bytes("data", data)
    out = ctypes.create_string_buffer(20)
    check(load().qs_hash160(data, len(data), out), "hash160")
    return out.raw


def hmac_sha3_256(key: bytes, msg: bytes) -> bytes:
    key, msg = _bytes("key", key), _bytes("msg", msg)
    out = ctypes.create_string_buffer(32)
    check(load().qs_hmac_sha3_256(key, len(key), msg, len(msg), out), "hmac_sha3_256")
    return out.raw


def hmac_sha256(key: bytes, msg: bytes) -> bytes:
    key, msg = _bytes("key", key), _bytes("msg", msg)
    out = ctypes.create_string_buffer(32)
    check(load().qs_hmac_sha256(key, len(key), msg, len(msg), out), "hmac_sha256")
    return out.raw


def hkdf_sha3_256(salt: bytes, ikm: bytes, info: bytes, length: int) -> bytes:
    salt, ikm, info = _bytes("salt", salt), _bytes("ikm", ikm), _bytes("info", info)
    if not 0 < length <= 255 * 32:
        raise ValueError("HKDF output length must be between 1 and 8160 bytes")
    out = ctypes.create_string_buffer(length)
    check(load().qs_hkdf_sha3_256(salt, len(salt), ikm, len(ikm), info, len(info), out, length), "hkdf_sha3_256")
    return out.raw


# ---------------------------------------------------------- AES-GCM, X25519 ---

def aes256_gcm_encrypt(key: bytes, iv: bytes, aad: bytes, plaintext: bytes) -> tuple[bytes, bytes]:
    _need("key", key, 32)
    iv, aad, pt = _bytes("iv", iv), _bytes("aad", aad), _bytes("plaintext", plaintext)
    if not iv:
        raise ValueError("iv must not be empty")
    ct = ctypes.create_string_buffer(max(1, len(pt)))
    tag = ctypes.create_string_buffer(16)
    check(load().qs_aes256_gcm_encrypt(key, iv, len(iv), aad, len(aad), pt, len(pt), ct, tag), "aes256_gcm_encrypt")
    return ct.raw[:len(pt)], tag.raw


def aes256_gcm_decrypt(key: bytes, iv: bytes, aad: bytes, ciphertext: bytes, tag: bytes) -> bytes:
    """Raises AuthenticationFailed when the tag does not match."""
    _need("key", key, 32)
    _need("tag", tag, 16)
    iv, aad, ct = _bytes("iv", iv), _bytes("aad", aad), _bytes("ciphertext", ciphertext)
    if not iv:
        raise ValueError("iv must not be empty")
    pt = ctypes.create_string_buffer(max(1, len(ct)))
    check(load().qs_aes256_gcm_decrypt(key, iv, len(iv), aad, len(aad), ct, len(ct), tag, pt), "aes256_gcm_decrypt")
    return pt.raw[:len(ct)]


def x25519_keygen(seed: Optional[bytes] = None) -> tuple[bytes, bytes]:
    if seed is not None:
        _need("seed", seed, 32)
    sk = ctypes.create_string_buffer(32)
    pk = ctypes.create_string_buffer(32)
    check(load().qs_x25519_keygen(seed, sk, pk), "x25519_keygen")
    return sk.raw, pk.raw


def x25519(private_key: bytes, peer_public_key: bytes) -> bytes:
    """Raises CryptoError for a low-order peer key (all-zero shared secret)."""
    _need("private_key", private_key, 32)
    _need("peer_public_key", peer_public_key, 32)
    ss = ctypes.create_string_buffer(32)
    check(load().qs_x25519_shared_secret(private_key, peer_public_key, ss), "x25519")
    return ss.raw


# ------------------------------------------------------------------ ML-KEM ---

def mlkem_sizes(variant: int) -> dict:
    vals = [ctypes.c_int32() for _ in range(4)]
    check(load().qs_mlkem_sizes(variant, *[ctypes.byref(v) for v in vals]), f"ML-KEM-{variant}")
    return dict(zip(("public_key", "private_key", "ciphertext", "shared_secret"), (v.value for v in vals)))


def mlkem_keygen(variant: int, seed: Optional[bytes] = None) -> tuple[bytes, bytes]:
    """Returns (encapsulation key, decapsulation key). seed = d || z (64 bytes)."""
    s = mlkem_sizes(variant)
    if seed is not None:
        _need("seed", seed, 64)
    pk = ctypes.create_string_buffer(s["public_key"])
    sk = ctypes.create_string_buffer(s["private_key"])
    check(load().qs_mlkem_keygen(variant, seed, pk, len(pk), sk, len(sk)), f"ML-KEM-{variant} keygen")
    return pk.raw, sk.raw


def mlkem_encaps(variant: int, ek: bytes, m: Optional[bytes] = None) -> tuple[bytes, bytes]:
    """Returns (ciphertext, shared secret). Raises InvalidKey for a key with coefficients >= q."""
    s = mlkem_sizes(variant)
    _need("encapsulation key", ek, s["public_key"])
    if m is not None:
        _need("m", m, 32)
    ct = ctypes.create_string_buffer(s["ciphertext"])
    ss = ctypes.create_string_buffer(32)
    check(load().qs_mlkem_encaps(variant, ek, len(ek), m, ct, len(ct), ss), f"ML-KEM-{variant} encaps")
    return ct.raw, ss.raw


def mlkem_decaps(variant: int, dk: bytes, ct: bytes) -> bytes:
    """Raises InvalidKey when the stored hash H(ek) inside dk is wrong (FIPS 203 section 7.3)."""
    s = mlkem_sizes(variant)
    _need("decapsulation key", dk, s["private_key"])
    _need("ciphertext", ct, s["ciphertext"])
    ss = ctypes.create_string_buffer(32)
    check(load().qs_mlkem_decaps(variant, dk, len(dk), ct, len(ct), ss), f"ML-KEM-{variant} decaps")
    return ss.raw


def mlkem_check_ek(variant: int, ek: bytes) -> bool:
    ek = _bytes("ek", ek)
    return check(load().qs_mlkem_check_ek(variant, ek, len(ek)), "mlkem_check_ek") == 1


def mlkem_check_dk(variant: int, dk: bytes) -> bool:
    dk = _bytes("dk", dk)
    return check(load().qs_mlkem_check_dk(variant, dk, len(dk)), "mlkem_check_dk") == 1


# ------------------------------------------------------------------ ML-DSA ---

def mldsa_sizes(variant: int) -> dict:
    vals = [ctypes.c_int32() for _ in range(3)]
    check(load().qs_mldsa_sizes(variant, *[ctypes.byref(v) for v in vals]), f"ML-DSA-{variant}")
    return dict(zip(("public_key", "private_key", "signature"), (v.value for v in vals)))


def mldsa_keygen(variant: int, seed: Optional[bytes] = None) -> tuple[bytes, bytes]:
    s = mldsa_sizes(variant)
    if seed is not None:
        _need("seed", seed, 32)
    pk = ctypes.create_string_buffer(s["public_key"])
    sk = ctypes.create_string_buffer(s["private_key"])
    check(load().qs_mldsa_keygen(variant, seed, pk, len(pk), sk, len(sk)), f"ML-DSA-{variant} keygen")
    return pk.raw, sk.raw


def _mode(mode: str, prehash: Optional[str]) -> tuple[int, int]:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    if mode == "prehash":
        if prehash not in HASHES:
            raise ValueError(f"pre-hash must be one of {', '.join(HASHES)}")
        return MODES[mode], HASHES[prehash]
    if prehash is not None:
        raise ValueError("a pre-hash function is only used with mode='prehash'")
    return MODES[mode], 0


def mldsa_sign(variant: int, sk: bytes, message: bytes, *, context: bytes = b"", mode: str = "pure",
               prehash: Optional[str] = None, rnd: Optional[bytes] = None, deterministic: bool = False) -> bytes:
    """FIPS 204 signing. rnd=None draws fresh randomness (hedged) unless deterministic=True."""
    s = mldsa_sizes(variant)
    _need("private key", sk, s["private_key"])
    m, ph = _mode(mode, prehash)
    message, context = _bytes("message", message), _bytes("context", context)
    if len(context) > 255:
        raise ValueError("context must be at most 255 bytes")
    if deterministic:
        if rnd is not None:
            raise ValueError("give either rnd or deterministic=True")
        rnd = bytes(32)
    if rnd is not None:
        _need("rnd", rnd, 32)
    sig = ctypes.create_string_buffer(s["signature"])
    n = ctypes.c_int32()
    check(load().qs_mldsa_sign_ex(variant, sk, len(sk), m, ph, context, len(context), message, len(message),
                                  rnd, sig, len(sig), ctypes.byref(n)), f"ML-DSA-{variant} sign")
    return sig.raw[:n.value]


def mldsa_verify(variant: int, pk: bytes, message: bytes, signature: bytes, *, context: bytes = b"",
                 mode: str = "pure", prehash: Optional[str] = None) -> bool:
    s = mldsa_sizes(variant)
    _need("public key", pk, s["public_key"])
    m, ph = _mode(mode, prehash)
    message, context, signature = _bytes("message", message), _bytes("context", context), _bytes("signature", signature)
    if len(context) > 255:
        raise ValueError("context must be at most 255 bytes")
    rc = load().qs_mldsa_verify_ex(variant, pk, len(pk), m, ph, context, len(context), message, len(message),
                                   signature, len(signature))
    return check(rc, f"ML-DSA-{variant} verify") == 1


# ----------------------------------------------------------------- SLH-DSA ---

def _slh_id(param_set: str) -> int:
    if param_set not in SLH_DSA_SETS:
        raise ValueError(f"unknown SLH-DSA parameter set {param_set!r}")
    return SLH_DSA_SETS[param_set]


def slhdsa_sizes(param_set: str) -> dict:
    vals = [ctypes.c_int32() for _ in range(3)]
    check(load().qs_slhdsa_sizes(_slh_id(param_set), *[ctypes.byref(v) for v in vals]), param_set)
    return dict(zip(("public_key", "private_key", "signature"), (v.value for v in vals)))


def slhdsa_keygen(param_set: str, seed: Optional[bytes] = None) -> tuple[bytes, bytes]:
    """seed = SK.seed || SK.prf || PK.seed (3n bytes)."""
    s = slhdsa_sizes(param_set)
    if seed is not None:
        _need("seed", seed, 3 * s["public_key"] // 2)
    pk = ctypes.create_string_buffer(s["public_key"])
    sk = ctypes.create_string_buffer(s["private_key"])
    check(load().qs_slhdsa_keygen(_slh_id(param_set), seed, len(seed) if seed else 0, pk, len(pk), sk, len(sk)),
          f"{param_set} keygen")
    return pk.raw, sk.raw


def slhdsa_sign(param_set: str, sk: bytes, message: bytes, *, context: bytes = b"", mode: str = "pure",
                prehash: Optional[str] = None, opt_rand: Optional[bytes] = None, deterministic: bool = False) -> bytes:
    """FIPS 205 signing. deterministic=True uses PK.seed as opt_rand (FIPS 205 section 9.2)."""
    s = slhdsa_sizes(param_set)
    _need("private key", sk, s["private_key"])
    n = s["public_key"] // 2
    if mode == "external_mu":
        raise ValueError("SLH-DSA has no external-mu interface")
    m, ph = _mode(mode, prehash)
    message, context = _bytes("message", message), _bytes("context", context)
    if len(context) > 255:
        raise ValueError("context must be at most 255 bytes")
    if deterministic:
        if opt_rand is not None:
            raise ValueError("give either opt_rand or deterministic=True")
        opt_rand = sk[2 * n:3 * n]
    if opt_rand is not None:
        _need("opt_rand", opt_rand, n)
    sig = ctypes.create_string_buffer(s["signature"])
    out_len = ctypes.c_int32()
    check(load().qs_slhdsa_sign_ex(_slh_id(param_set), sk, len(sk), m, ph, context, len(context), message,
                                   len(message), opt_rand, len(opt_rand) if opt_rand else 0, sig, len(sig),
                                   ctypes.byref(out_len)), f"{param_set} sign")
    return sig.raw[:out_len.value]


def slhdsa_verify(param_set: str, pk: bytes, message: bytes, signature: bytes, *, context: bytes = b"",
                  mode: str = "pure", prehash: Optional[str] = None) -> bool:
    s = slhdsa_sizes(param_set)
    _need("public key", pk, s["public_key"])
    if mode == "external_mu":
        raise ValueError("SLH-DSA has no external-mu interface")
    m, ph = _mode(mode, prehash)
    message, context, signature = _bytes("message", message), _bytes("context", context), _bytes("signature", signature)
    if len(context) > 255:
        raise ValueError("context must be at most 255 bytes")
    rc = load().qs_slhdsa_verify_ex(_slh_id(param_set), pk, len(pk), m, ph, context, len(context), message,
                                    len(message), signature, len(signature))
    return check(rc, f"{param_set} verify") == 1


# ------------------------------------------------- QSENV1 envelope (own format) ---

@dataclass(frozen=True)
class Envelope:
    """QSENV1: this project's own format (X25519 + ML-KEM-768, HKDF-SHA3-256, AES-256-GCM)."""
    ephemeral_public_key: bytes  # 32
    mlkem_ciphertext: bytes      # 1088
    nonce: bytes                 # 12
    tag: bytes                   # 16
    ciphertext: bytes


def envelope_keygen(seed: Optional[bytes] = None) -> tuple[bytes, bytes]:
    if seed is not None:
        _need("seed", seed, 96)
    pk = ctypes.create_string_buffer(1216)
    sk = ctypes.create_string_buffer(2464)
    check(load().qs_hybrid_keygen(seed, pk, len(pk), sk, len(sk)), "envelope_keygen")
    return pk.raw, sk.raw


def envelope_encrypt(public_key: bytes, plaintext: bytes, aad: bytes = b"") -> Envelope:
    _need("public key", public_key, 1216)
    plaintext, aad = _bytes("plaintext", plaintext), _bytes("aad", aad)
    eph = ctypes.create_string_buffer(32)
    kct = ctypes.create_string_buffer(1088)
    nonce = ctypes.create_string_buffer(12)
    tag = ctypes.create_string_buffer(16)
    ct = ctypes.create_string_buffer(max(1, len(plaintext)))
    check(load().qs_hybrid_encrypt(public_key, len(public_key), aad, len(aad), plaintext, len(plaintext), None,
                                   eph, kct, nonce, tag, ct), "envelope_encrypt")
    return Envelope(eph.raw, kct.raw, nonce.raw, tag.raw, ct.raw[:len(plaintext)])


def envelope_decrypt(private_key: bytes, env: Envelope, aad: bytes = b"") -> bytes:
    """Raises AuthenticationFailed if any field was changed or the key is wrong."""
    _need("private key", private_key, 2464)
    _need("ephemeral public key", env.ephemeral_public_key, 32)
    _need("ML-KEM ciphertext", env.mlkem_ciphertext, 1088)
    _need("nonce", env.nonce, 12)
    _need("tag", env.tag, 16)
    aad = _bytes("aad", aad)
    out = ctypes.create_string_buffer(max(1, len(env.ciphertext)))
    check(load().qs_hybrid_decrypt(private_key, len(private_key), env.ephemeral_public_key, env.mlkem_ciphertext,
                                   env.nonce, env.tag, aad, len(aad), env.ciphertext, len(env.ciphertext), out),
          "envelope_decrypt")
    return out.raw[:len(env.ciphertext)]


# --------------------------------------------- secp256k1 (NOT constant time) ---

def secp256k1_pubkey(seckey: bytes) -> dict:
    """Returns compressed (33), uncompressed (65) and x-only (32) public keys."""
    _need("secret key", seckey, 32)
    c33, u65, x32 = (ctypes.create_string_buffer(n) for n in (33, 65, 32))
    check(load().qs_secp256k1_pubkey(seckey, c33, u65, x32), "secp256k1_pubkey")
    return {"compressed": c33.raw, "uncompressed": u65.raw, "xonly": x32.raw}


def ecdsa_sign(seckey: bytes, msghash: bytes) -> bytes:
    """RFC 6979 deterministic ECDSA, low-S, compact r || s."""
    _need("secret key", seckey, 32)
    _need("message hash", msghash, 32)
    sig = ctypes.create_string_buffer(64)
    check(load().qs_ecdsa_secp256k1_sign(seckey, msghash, sig), "ecdsa_sign")
    return sig.raw


def ecdsa_verify(pubkey: bytes, msghash: bytes, sig64: bytes) -> bool:
    pubkey = _bytes("pubkey", pubkey)
    _need("message hash", msghash, 32)
    _need("signature", sig64, 64)
    return check(load().qs_ecdsa_secp256k1_verify(pubkey, len(pubkey), msghash, sig64), "ecdsa_verify") == 1


def ecdsa_verify_der(pubkey: bytes, msghash: bytes, der: bytes) -> bool:
    """Strict DER (BIP-66) and low-S (BIP-146), as Bitcoin requires."""
    pubkey, der = _bytes("pubkey", pubkey), _bytes("signature", der)
    _need("message hash", msghash, 32)
    return check(load().qs_ecdsa_secp256k1_verify_der(pubkey, len(pubkey), msghash, der, len(der)), "ecdsa_verify_der") == 1


def ecdsa_sig_to_der(sig64: bytes) -> bytes:
    _need("signature", sig64, 64)
    out = ctypes.create_string_buffer(72)
    n = ctypes.c_int32()
    check(load().qs_ecdsa_sig_to_der(sig64, out, 72, ctypes.byref(n)), "ecdsa_sig_to_der")
    return out.raw[:n.value]


def bip340_sign(seckey: bytes, message: bytes, aux: Optional[bytes] = None) -> bytes:
    """BIP-340 Schnorr signature of a message of any length. aux=None draws fresh randomness."""
    _need("secret key", seckey, 32)
    message = _bytes("message", message)
    if aux is None:
        aux = random_bytes(32)
    _need("aux", aux, 32)
    sig = ctypes.create_string_buffer(64)
    check(load().qs_bip340_sign_msg(seckey, message, len(message), aux, sig), "bip340_sign")
    return sig.raw


def bip340_verify(xonly: bytes, message: bytes, sig: bytes) -> bool:
    _need("x-only public key", xonly, 32)
    _need("signature", sig, 64)
    message = _bytes("message", message)
    return check(load().qs_bip340_verify_msg(xonly, message, len(message), sig), "bip340_verify") == 1


def tagged_hash(tag: str, data: bytes) -> bytes:
    data = _bytes("data", data)
    out = ctypes.create_string_buffer(32)
    check(load().qs_bip340_tagged_hash(tag.encode("ascii"), data, len(data), out), "tagged_hash")
    return out.raw


def taproot_tweak(internal_xonly: bytes, merkle_root: Optional[bytes]) -> tuple[bytes, int]:
    """BIP-341 output key Q = P + H_TapTweak(P || root)G. Returns (x-only Q, parity of Q)."""
    _need("internal key", internal_xonly, 32)
    if merkle_root is not None:
        _need("merkle root", merkle_root, 32)
    out = ctypes.create_string_buffer(32)
    parity = ctypes.c_int32()
    check(load().qs_secp256k1_taproot_tweak(internal_xonly, merkle_root, out, ctypes.byref(parity)), "taproot_tweak")
    return out.raw, parity.value


def tapleaf_hash(leaf_version: int, script: bytes) -> bytes:
    script = _bytes("script", script)
    out = ctypes.create_string_buffer(32)
    check(load().qs_tapleaf_hash(leaf_version, script, len(script), out), "tapleaf_hash")
    return out.raw


def tapbranch_hash(a: bytes, b: bytes) -> bytes:
    _need("a", a, 32)
    _need("b", b, 32)
    out = ctypes.create_string_buffer(32)
    check(load().qs_tapbranch_hash(a, b, out), "tapbranch_hash")
    return out.raw


def p2mr_root_from_control(script: bytes, control: bytes) -> bytes:
    """BIP-360: recompute the Merkle root from a leaf script and its control block.
    Raises ValueError for a malformed control block."""
    script, control = _bytes("script", script), _bytes("control block", control)
    out = ctypes.create_string_buffer(32)
    check(load().qs_p2mr_root_from_control(script, len(script), control, len(control), out), "p2mr_root_from_control")
    return out.raw


# ----------------------------------------------- dual witness (own experiment) ---

def dualsig_sizes(pqc_alg: int) -> dict:
    vals = [ctypes.c_int32() for _ in range(3)]
    check(load().qs_dualsig_pqc_sizes(pqc_alg, *[ctypes.byref(v) for v in vals]), "dualsig_sizes")
    return dict(zip(("public_key", "private_key", "signature"), (v.value for v in vals)))


def dualsig_commitment(pqc_alg: int, xonly: bytes, pqc_pk: bytes) -> bytes:
    _need("x-only key", xonly, 32)
    pqc_pk = _bytes("post-quantum public key", pqc_pk)
    out = ctypes.create_string_buffer(32)
    check(load().qs_dualsig_commitment(pqc_alg, xonly, pqc_pk, len(pqc_pk), out), "dualsig_commitment")
    return out.raw


def dualsig_sign(pqc_alg: int, seckey: bytes, pqc_sk: bytes, pqc_pk: bytes, sighash: bytes,
                 aux: Optional[bytes] = None) -> dict:
    _need("secret key", seckey, 32)
    _need("sighash", sighash, 32)
    s = dualsig_sizes(pqc_alg)
    _need("post-quantum private key", pqc_sk, s["private_key"])
    _need("post-quantum public key", pqc_pk, s["public_key"])
    if aux is not None:
        _need("aux", aux, 32)
    xonly, commit, anchor, ssig = (ctypes.create_string_buffer(n) for n in (32, 32, 32, 64))
    psig = ctypes.create_string_buffer(s["signature"])
    n = ctypes.c_int32()
    check(load().qs_dualsig_sign(pqc_alg, seckey, pqc_sk, len(pqc_sk), pqc_pk, len(pqc_pk), sighash, aux, xonly,
                                 commit, anchor, ssig, psig, len(psig), ctypes.byref(n)), "dualsig_sign")
    return {"xonly": xonly.raw, "commitment": commit.raw, "anchor": anchor.raw,
            "schnorr_signature": ssig.raw, "pqc_signature": psig.raw[:n.value]}


def dualsig_verify(pqc_alg: int, xonly: bytes, pqc_pk: bytes, commitment: bytes, sighash: bytes,
                   schnorr_sig: bytes, pqc_sig: bytes) -> dict:
    _need("x-only key", xonly, 32)
    _need("commitment", commitment, 32)
    _need("sighash", sighash, 32)
    _need("Schnorr signature", schnorr_sig, 64)
    pqc_pk, pqc_sig = _bytes("post-quantum public key", pqc_pk), _bytes("post-quantum signature", pqc_sig)
    c_ok, cl_ok, pq_ok = ctypes.c_int32(), ctypes.c_int32(), ctypes.c_int32()
    rc = load().qs_dualsig_verify(pqc_alg, xonly, pqc_pk, len(pqc_pk), commitment, sighash, schnorr_sig, pqc_sig,
                                  len(pqc_sig), ctypes.byref(c_ok), ctypes.byref(cl_ok), ctypes.byref(pq_ok))
    valid = check(rc, "dualsig_verify") == 1
    return {"valid": valid, "commitment_ok": c_ok.value == 1, "schnorr_ok": cl_ok.value == 1, "pqc_ok": pq_ok.value == 1}
