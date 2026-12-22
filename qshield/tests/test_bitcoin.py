"""Bitcoin pieces beyond the official vectors: addresses, the dual-witness experiment,
and a comparison with an independent pure-Python secp256k1."""

import hashlib
import os
import random

import pytest

from qshield import crypto
from qshield.bitcoin import addresses, dualsig, p2mr
from reference_secp256k1 import ecdsa_sign_rfc6979, pubkey_formats, schnorr_sign, taproot_tweak


def test_address_type_comes_from_the_address():
    genesis = addresses.classify("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa")
    assert genesis.type == "P2PKH" and genesis.network == "mainnet"
    tr = addresses.classify("bc1p2wsldez5mud2yam29q22wgfh9439spgduvct83k3pm50fcxa5dps59h4z5")
    assert tr.type == "P2TR" and "long exposure" in tr.exposure
    mr = addresses.classify("bc1zdskuzp4ts94h87ws0c7drmev3sf9dagewj8qsylyahfyqhf800hsam4d6e")
    assert mr.type.startswith("P2MR") and mr.witness_version == 2
    with pytest.raises(ValueError):
        addresses.classify("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb")  # checksum


def test_p2mr_refuses_an_internal_key_and_a_missing_tree():
    with pytest.raises(p2mr.P2MRError):
        p2mr.output({"id": 0, "script": "51", "leafVersion": 192}, internal_pubkey="d6" * 32)
    with pytest.raises(p2mr.P2MRError):
        p2mr.output(None)


def test_dual_witness_binds_both_keys():
    """The audit's attack: a thief who has the victim's ML-DSA key and his OWN Schnorr key."""
    victim = dualsig.new_key("ML-DSA-44")
    thief = dualsig.new_key("ML-DSA-44")
    sighash = hashlib.sha256(b"spend").digest()
    honest = dualsig.sign(victim, sighash)
    assert dualsig.verify("ML-DSA-44", victim.xonly, victim.pqc_public, victim.commitment, sighash,
                          honest["schnorr_signature"], honest["pqc_signature"])["valid"]
    # The thief signs the anchor with his Schnorr key but must present the victim's commitment.
    forged_key = dualsig.DualKey("ML-DSA-44", thief.schnorr_secret, thief.xonly, victim.pqc_public,
                                 victim.pqc_secret, victim.commitment)
    forged = dualsig.sign(forged_key, sighash)
    result = dualsig.verify("ML-DSA-44", thief.xonly, victim.pqc_public, victim.commitment, sighash,
                            forged["schnorr_signature"], forged["pqc_signature"])
    assert not result["valid"] and not result["commitment_ok"]


def test_post_quantum_key_is_not_derived_from_the_curve_key(monkeypatch):
    calls = []
    real = crypto.mldsa_keygen

    def spy(variant, seed=None):
        calls.append(seed)
        return real(variant, seed)

    monkeypatch.setattr(crypto, "mldsa_keygen", spy)
    dualsig.new_key("ML-DSA-65")
    assert calls == [None]  # fresh randomness inside the library, no seed from the Schnorr key


@pytest.mark.parametrize("seed", range(12))
def test_same_signatures_as_an_independent_pure_python_implementation(seed):
    rnd = random.Random(seed)
    sk = rnd.randbytes(32)
    msg = rnd.randbytes(32)
    ours = crypto.secp256k1_pubkey(sk)
    c33, u65, x32 = pubkey_formats(sk)
    assert (ours["compressed"], ours["uncompressed"], ours["xonly"]) == (c33, u65, x32)
    assert crypto.ecdsa_sign(sk, msg) == ecdsa_sign_rfc6979(sk, msg)
    aux = rnd.randbytes(32)
    assert crypto.bip340_sign(sk, msg, aux) == schnorr_sign(sk, msg, aux)
    root = rnd.randbytes(32)
    assert crypto.taproot_tweak(x32, root) == taproot_tweak(x32, root)
