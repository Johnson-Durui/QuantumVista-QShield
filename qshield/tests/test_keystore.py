"""Private keys exist on disk only encrypted under the passphrase."""

import json

import pytest

from qshield.keystore import KeyStore, KeyStoreError, WrongPassphrase


def test_sign_and_verify_with_a_stored_key(qshield_home):
    ks = KeyStore()
    rec = ks.create("release key", "ML-DSA-65", "correct horse battery")
    sig = ks.sign(rec.id, "correct horse battery", b"v1.0.tar.gz")
    assert ks.verify("ML-DSA-65", rec.public_key, b"v1.0.tar.gz", sig)
    assert [r.id for r in ks.list()] == [rec.id]


def test_the_private_key_is_not_in_the_file_in_clear(qshield_home):
    ks = KeyStore()
    rec = ks.create("k", "ML-DSA-44", "passphrase-123")
    sk = ks.private_key(rec.id, "passphrase-123")
    raw = (qshield_home / "keys" / f"{rec.id}.json").read_bytes()
    assert sk[:32] not in raw and sk.hex()[:64].encode() not in raw
    doc = json.loads(raw)
    assert doc["private_key"]["kdf"] == "scrypt" and doc["private_key"]["cipher"] == "AES-256-GCM"


def test_wrong_passphrase_and_edited_file_are_refused(qshield_home):
    ks = KeyStore()
    rec = ks.create("k", "ML-DSA-44", "passphrase-123")
    with pytest.raises(WrongPassphrase):
        ks.sign(rec.id, "passphrase-124", b"m")
    path = qshield_home / "keys" / f"{rec.id}.json"
    doc = json.loads(path.read_text())
    doc["algorithm"] = "ML-DSA-65"  # the public part is bound to the encrypted private key
    path.write_text(json.dumps(doc))
    with pytest.raises(WrongPassphrase):
        ks.private_key(rec.id, "passphrase-123")


def test_a_revoked_key_no_longer_signs(qshield_home):
    ks = KeyStore()
    rec = ks.create("k", "SLH-DSA-SHAKE-128f", "passphrase-123")
    ks.revoke(rec.id, "laptop lost")
    with pytest.raises(KeyStoreError, match="revoked"):
        ks.sign(rec.id, "passphrase-123", b"m")
    assert ks.get(rec.id).revoked["reason"] == "laptop lost"


def test_envelope_through_the_store(qshield_home):
    ks = KeyStore()
    rec = ks.create("inbox", "QSENV1", "passphrase-123")
    env = ks.encrypt(rec.id, b"secret", b"aad")
    assert ks.decrypt(rec.id, "passphrase-123", env, b"aad") == b"secret"


def test_short_passphrase_and_unknown_algorithm_are_refused(qshield_home):
    ks = KeyStore()
    with pytest.raises(KeyStoreError):
        ks.create("k", "ML-DSA-65", "short")
    with pytest.raises(KeyStoreError):
        ks.create("k", "RSA-2048", "long enough passphrase")


def test_a_file_held_for_a_moment_is_tried_again(monkeypatch):
    from qshield import keystore
    monkeypatch.setattr(keystore.os, "name", "nt")
    monkeypatch.setattr(keystore.time, "sleep", lambda s: None)
    left = [PermissionError(), PermissionError()]

    def action():
        if left:
            raise left.pop()
        return "done"

    assert keystore._patiently(action) == "done"

    def never():
        raise PermissionError("still held")

    with pytest.raises(PermissionError):
        keystore._patiently(never)
