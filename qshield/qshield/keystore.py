"""A small file-based key store.

Each key is one JSON file. The public part is plain; the private key is
encrypted with AES-256-GCM under a key derived from a passphrase with scrypt
(N = 2^15, r = 8, p = 1). The public metadata is the AES-GCM associated data,
so swapping the public key or the algorithm in the file makes decryption fail.
Without the passphrase the private key cannot be read; there is no recovery.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import crypto

FORMAT = "qshield-key-1"
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}
SIGNATURE_ALGORITHMS = ["ML-DSA-44", "ML-DSA-65", "ML-DSA-87", *crypto.SLH_DSA_SETS]
KEM_ALGORITHMS = ["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024", "QSENV1"]
ALGORITHMS = SIGNATURE_ALGORITHMS + KEM_ALGORITHMS
_ID = re.compile(r"^[a-f0-9]{16}$")


class KeyStoreError(ValueError):
    pass


class WrongPassphrase(KeyStoreError):
    pass


def default_home() -> Path:
    env = os.environ.get("QSHIELD_HOME", "").strip()
    return Path(env).expanduser() if env else Path.home() / ".qshield"


def _patiently(action):
    """On Windows a virus scanner may hold a file for a moment after it was written: try again for up to a second."""
    for wait in (0.02, 0.05, 0.1, 0.3, 0.5):
        try:
            return action()
        except PermissionError:
            if os.name != "nt":
                raise
            time.sleep(wait)
    return action()


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"), validate=True)


def _kdf(passphrase: str, salt: bytes, params: dict) -> bytes:
    if not passphrase:
        raise KeyStoreError("a passphrase is required")
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=params["n"], r=params["r"], p=params["p"],
                          maxmem=128 * 1024 * 1024, dklen=32)


def _generate(algorithm: str) -> tuple[bytes, bytes]:
    if algorithm.startswith("ML-DSA-"):
        return crypto.mldsa_keygen(int(algorithm.rsplit("-", 1)[1]))
    if algorithm.startswith("SLH-DSA-"):
        return crypto.slhdsa_keygen(algorithm)
    if algorithm.startswith("ML-KEM-"):
        return crypto.mlkem_keygen(int(algorithm.rsplit("-", 1)[1]))
    if algorithm == "QSENV1":
        return crypto.envelope_keygen()
    raise KeyStoreError(f"unknown algorithm {algorithm!r}")


@dataclass
class KeyRecord:
    id: str
    label: str
    algorithm: str
    created: str
    public_key: bytes
    revoked: Optional[dict]

    def public_json(self) -> dict:
        return {"id": self.id, "label": self.label, "algorithm": self.algorithm, "created": self.created,
                "public_key": _b64(self.public_key), "public_key_bytes": len(self.public_key),
                "fingerprint": hashlib.sha256(self.public_key).hexdigest()[:32], "revoked": self.revoked}


class KeyStore:
    def __init__(self, home: Optional[Path] = None):
        self.dir = (home or default_home()) / "keys"
        self._lock = threading.Lock()

    def _path(self, key_id: str) -> Path:
        if not _ID.match(key_id):
            raise KeyStoreError("malformed key id")
        return self.dir / f"{key_id}.json"

    @staticmethod
    def _aad(doc: dict) -> bytes:
        bound = {k: doc[k] for k in ("format", "id", "label", "algorithm", "created", "public_key")}
        return json.dumps(bound, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def create(self, label: str, algorithm: str, passphrase: str) -> KeyRecord:
        if algorithm not in ALGORITHMS:
            raise KeyStoreError(f"algorithm must be one of {', '.join(ALGORITHMS)}")
        label = label.strip()[:80] or algorithm
        if len(passphrase) < 8:
            raise KeyStoreError("the passphrase must have at least 8 characters")
        pk, sk = _generate(algorithm)
        key_id = crypto.random_bytes(8).hex()
        doc = {"format": FORMAT, "id": key_id, "label": label, "algorithm": algorithm,
               "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "public_key": _b64(pk), "revoked": None}
        salt, nonce = crypto.random_bytes(16), crypto.random_bytes(12)
        ct, tag = crypto.aes256_gcm_encrypt(_kdf(passphrase, salt, SCRYPT), nonce, self._aad(doc), sk)
        doc["private_key"] = {"kdf": "scrypt", **SCRYPT, "salt": _b64(salt), "cipher": "AES-256-GCM",
                              "nonce": _b64(nonce), "ciphertext": _b64(ct), "tag": _b64(tag)}
        with self._lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            path = self._path(key_id)
            tmp = path.with_suffix(".tmp")
            _patiently(lambda: tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8"))
            _patiently(lambda: os.replace(tmp, path))
        return self._record(doc)

    @staticmethod
    def _record(doc: dict) -> KeyRecord:
        return KeyRecord(doc["id"], doc["label"], doc["algorithm"], doc["created"], _unb64(doc["public_key"]),
                         doc.get("revoked"))

    def _load(self, key_id: str) -> dict:
        path = self._path(key_id)
        if not path.is_file():
            raise KeyStoreError(f"no key {key_id}")
        doc = json.loads(_patiently(lambda: path.read_text(encoding="utf-8")))
        if doc.get("format") != FORMAT:
            raise KeyStoreError("unknown key file format")
        return doc

    def get(self, key_id: str) -> KeyRecord:
        return self._record(self._load(key_id))

    def list(self) -> list[KeyRecord]:
        if not self.dir.is_dir():
            return []
        out = []
        for p in sorted(self.dir.glob("*.json")):
            try:
                out.append(self._record(self._load(p.stem)))
            except (KeyStoreError, ValueError, KeyError):
                continue
        return sorted(out, key=lambda r: r.created)

    def private_key(self, key_id: str, passphrase: str) -> bytes:
        doc = self._load(key_id)
        enc = doc["private_key"]
        key = _kdf(passphrase, _unb64(enc["salt"]), {"n": enc["n"], "r": enc["r"], "p": enc["p"]})
        try:
            return crypto.aes256_gcm_decrypt(key, _unb64(enc["nonce"]), self._aad(doc), _unb64(enc["ciphertext"]),
                                             _unb64(enc["tag"]))
        except crypto.AuthenticationFailed as exc:
            raise WrongPassphrase("wrong passphrase, or the key file was changed") from exc

    def revoke(self, key_id: str, reason: str) -> KeyRecord:
        with self._lock:
            doc = self._load(key_id)
            if not doc.get("revoked"):
                doc["revoked"] = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "reason": reason.strip()[:200]}
                path = self._path(key_id)
                tmp = path.with_suffix(".tmp")
                _patiently(lambda: tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8"))
                _patiently(lambda: os.replace(tmp, path))
        return self._record(doc)

    # ------------------------------------------------------------------ use ---

    def sign(self, key_id: str, passphrase: str, message: bytes, context: bytes = b"") -> bytes:
        rec = self.get(key_id)
        if rec.revoked:
            raise KeyStoreError(f"key {key_id} was revoked on {rec.revoked['at']}; it no longer signs")
        if rec.algorithm not in SIGNATURE_ALGORITHMS:
            raise KeyStoreError(f"{rec.algorithm} is not a signature algorithm")
        sk = self.private_key(key_id, passphrase)
        if rec.algorithm.startswith("ML-DSA-"):
            return crypto.mldsa_sign(int(rec.algorithm.rsplit("-", 1)[1]), sk, message, context=context)
        return crypto.slhdsa_sign(rec.algorithm, sk, message, context=context)

    @staticmethod
    def verify(algorithm: str, public_key: bytes, message: bytes, signature: bytes, context: bytes = b"") -> bool:
        if algorithm.startswith("ML-DSA-"):
            return crypto.mldsa_verify(int(algorithm.rsplit("-", 1)[1]), public_key, message, signature, context=context)
        if algorithm in crypto.SLH_DSA_SETS:
            return crypto.slhdsa_verify(algorithm, public_key, message, signature, context=context)
        raise KeyStoreError(f"{algorithm} is not a signature algorithm")

    def encrypt(self, key_id: str, plaintext: bytes, aad: bytes = b"") -> crypto.Envelope:
        rec = self.get(key_id)
        if rec.algorithm != "QSENV1":
            raise KeyStoreError("encryption needs a QSENV1 key")
        if rec.revoked:
            raise KeyStoreError(f"key {key_id} was revoked on {rec.revoked['at']}")
        return crypto.envelope_encrypt(rec.public_key, plaintext, aad)

    def decrypt(self, key_id: str, passphrase: str, env: crypto.Envelope, aad: bytes = b"") -> bytes:
        rec = self.get(key_id)
        if rec.algorithm != "QSENV1":
            raise KeyStoreError("decryption needs a QSENV1 key")
        return crypto.envelope_decrypt(self.private_key(key_id, passphrase), env, aad)
