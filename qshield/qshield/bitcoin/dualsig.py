"""Dual witness: an experiment of this project, not part of any BIP.

Bitcoin has no post-quantum signature today, and BIP-360 (P2MR) does not add
one. This experiment asks what a spend would look like if it had to carry two
signatures over the same transaction hash: a BIP-340 Schnorr signature and an
ML-DSA (or SLH-DSA) signature. A 32-byte commitment binds both public keys, so
neither can be replaced by an attacker's own key.

The two private keys are generated independently from the operating system's
random generator. The post-quantum key is never computed from the elliptic-curve
key: a quantum computer that recovers the elliptic-curve key must learn nothing
about the other one.
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import crypto

ALGORITHMS = {"ML-DSA-44": 44, "ML-DSA-65": 65, "ML-DSA-87": 87,
              "SLH-DSA-SHAKE-128s": crypto.SLH_DSA_SETS["SLH-DSA-SHAKE-128s"]}


@dataclass(frozen=True)
class DualKey:
    algorithm: str
    schnorr_secret: bytes
    xonly: bytes
    pqc_public: bytes
    pqc_secret: bytes
    commitment: bytes


def new_key(algorithm: str = "ML-DSA-65") -> DualKey:
    code = ALGORITHMS[algorithm]
    while True:
        secret = crypto.random_bytes(32)
        try:
            xonly = crypto.secp256k1_pubkey(secret)["xonly"]
            break
        except crypto.InvalidKey:  # probability about 2^-128: zero or >= group order
            continue
    if algorithm.startswith("ML-DSA"):
        pk, sk = crypto.mldsa_keygen(code)
    else:
        pk, sk = crypto.slhdsa_keygen(algorithm)
    return DualKey(algorithm, secret, xonly, pk, sk, crypto.dualsig_commitment(code, xonly, pk))


def sign(key: DualKey, sighash: bytes) -> dict:
    return crypto.dualsig_sign(ALGORITHMS[key.algorithm], key.schnorr_secret, key.pqc_secret, key.pqc_public, sighash)


def verify(algorithm: str, xonly: bytes, pqc_public: bytes, commitment: bytes, sighash: bytes,
           schnorr_signature: bytes, pqc_signature: bytes) -> dict:
    return crypto.dualsig_verify(ALGORITHMS[algorithm], xonly, pqc_public, commitment, sighash,
                                 schnorr_signature, pqc_signature)


def sizes(algorithm: str) -> dict:
    """Byte sizes of what a spend would carry, next to a plain Schnorr spend."""
    s = crypto.dualsig_sizes(ALGORITHMS[algorithm])
    return {"schnorr_signature": 64, "xonly_key": 32, "pqc_public_key": s["public_key"],
            "pqc_signature": s["signature"], "commitment": 32}
