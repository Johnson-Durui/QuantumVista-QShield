"""A local HTTP API over the same functions as the command line, for programs on this computer.

Safety rules, all enforced here and tested in tests/test_server.py:
  * every /api request except /api/health needs the token printed at start-up;
  * the Host header must name this machine (no DNS rebinding);
  * a request sent by another website is refused (Origin header);
  * no CORS headers: other websites cannot read the answers;
  * no answer contains a file path or a private key.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import ipaddress
import secrets
import socket
from pathlib import PurePath
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from .. import __version__, crypto
from ..native import info as native_info
from ..keystore import ALGORITHMS, KeyStore, KeyStoreError, WrongPassphrase

MAX_B64 = 2 * 1024 * 1024
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
EVERY_ADDRESS = {"0.0.0.0", "::"}
ABOUT = ("This is the QShield local API. /api/health answers without a token; everything else needs the header "
         "X-QShield-Token printed at start-up.\n\n")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewKey(Strict):
    label: str = Field("", max_length=80)
    algorithm: str
    passphrase: str = Field(..., min_length=8, max_length=1024)


class Revoke(Strict):
    reason: str = Field("", max_length=200)


class SignReq(Strict):
    key_id: str
    passphrase: str = Field(..., max_length=1024)
    message_b64: str = Field(..., max_length=MAX_B64)
    context: str = Field("", max_length=255)


class VerifyReq(Strict):
    key_id: Optional[str] = None
    algorithm: Optional[str] = None
    public_key_b64: Optional[str] = Field(None, max_length=MAX_B64)
    message_b64: str = Field(..., max_length=MAX_B64)
    signature_b64: str = Field(..., max_length=MAX_B64)
    context: str = Field("", max_length=255)


class EncryptReq(Strict):
    key_id: str
    plaintext_b64: str = Field(..., max_length=MAX_B64)
    aad: str = Field("", max_length=1024)


class EnvelopeIn(Strict):
    ephemeral_public_key: str
    mlkem_ciphertext: str
    nonce: str
    tag: str
    ciphertext: str = Field(..., max_length=MAX_B64)


class DecryptReq(Strict):
    key_id: str
    passphrase: str = Field(..., max_length=1024)
    envelope: EnvelopeIn
    aad: str = Field("", max_length=1024)


class ScanReq(Strict):
    text: str = Field(..., max_length=1_000_000)
    filename: str = Field("snippet.py", max_length=200)


class AddressReq(Strict):
    address: str = Field(..., max_length=120)


class TreeReq(Strict):
    script_tree: Any
    hrp: str = Field("bc", pattern="^(bc|tb|bcrt)$")


class DualSignReq(Strict):
    algorithm: str = "ML-DSA-65"
    message: str = Field(..., max_length=10_000)


class DualVerifyReq(Strict):
    algorithm: str
    xonly: str
    pqc_public_key: str = Field(..., max_length=MAX_B64)
    commitment: str
    sighash: str
    schnorr_signature: str
    pqc_signature: str = Field(..., max_length=MAX_B64)


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _unb64(s: str, what: str) -> bytes:
    try:
        return base64.b64decode(s.encode("ascii"), validate=True)
    except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
        raise HTTPException(422, f"{what} is not valid base64") from exc


def _names_this_computer(host_header: str, listening_on: str) -> bool:
    """Whether the Host header is one this server can be reached by. A website can point its own name at this
    computer (DNS rebinding), but the browser then still sends that name, and it is not one of these."""
    name = host_header[1:].split("]")[0] if host_header.startswith("[") else host_header.split(":")[0]
    name = name.lower()
    if name in LOOPBACK or name == listening_on.lower():
        return True
    if listening_on not in EVERY_ADDRESS:
        return False
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return name == socket.gethostname().lower()


def create_app(host: str = "127.0.0.1", port: int = 8788, token: Optional[str] = None,
               keystore: Optional[KeyStore] = None) -> tuple[FastAPI, str]:
    token = token or secrets.token_urlsafe(24)
    ks = keystore or KeyStore()
    lib = native_info()  # raises NativeCoreUnavailable: the server does not start without the library
    app = FastAPI(title="QShield local API", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host_header = request.headers.get("host", "")
        if not _names_this_computer(host_header, host):
            return JSONResponse({"error": "unknown host"}, status_code=400)
        path = request.url.path
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin is not None and origin != f"http://{host_header}":
                return JSONResponse({"error": "cross-origin request refused"}, status_code=403)
        if path.startswith("/api/") and path != "/api/health":
            given = request.headers.get("x-qshield-token", "")
            if not hmac.compare_digest(given.encode(), token.encode()):
                return JSONResponse({"error": "missing or wrong token: send the X-QShield-Token header printed at start-up"}, status_code=401)
        response: Response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(KeyStoreError)
    async def ks_error(_req: Request, exc: KeyStoreError):
        return JSONResponse({"error": str(exc)}, status_code=403 if isinstance(exc, WrongPassphrase) else 400)

    @app.exception_handler(crypto.CryptoError)
    async def crypto_error(_req: Request, exc: crypto.CryptoError):
        return JSONResponse({"error": str(exc)}, status_code=400)

    @app.exception_handler(ValueError)
    async def value_error(_req: Request, exc: ValueError):
        return JSONResponse({"error": str(exc)}, status_code=400)

    # ------------------------------------------------------------- status
    @app.get("/", include_in_schema=False)
    def about() -> PlainTextResponse:
        routes = [(r.path, m) for r in app.routes if r.path.startswith("/api/") for m in r.methods - {"HEAD"}]
        return PlainTextResponse(ABOUT + "".join(f"{m:<5} {path}\n" for path, m in sorted(routes)))

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__,
                "library": {k: lib[k] for k in ("version", "platform", "compiler", "avx2", "openmp", "algorithms")}}

    @app.post("/api/conformance/quick")
    async def conformance_quick() -> dict:
        from ..conformance.runner import run_pack, summary_rows
        quick = {"hash", "hmac", "hmac.check", "aes_gcm", "x25519", "mlkem.keygen", "mlkem.encaps", "mlkem.decaps",
                 "mlkem.dkcheck", "mldsa.keygen", "mldsa.sign", "mldsa.verify", "slhdsa.keygen", "ecdsa.verify_der",
                 "bip340.sign", "bip340.verify", "p2mr.output", "p2mr.validate"}
        rep = await run_in_threadpool(run_pack, "core", None, quick, 3)
        return {"cases": len(rep.results), "passed": rep.passed, "failed": rep.failed, "skipped": rep.skipped,
                "seconds": round(rep.seconds, 2), "rows": summary_rows(rep),
                "failures": [f for row in rep.rows() for f in row["failures"]]}

    # --------------------------------------------------------------- keys
    @app.get("/api/keys")
    def list_keys() -> dict:
        return {"keys": [r.public_json() for r in ks.list()], "algorithms": ALGORITHMS}

    @app.post("/api/keys")
    async def new_key(req: NewKey) -> dict:
        rec = await run_in_threadpool(ks.create, req.label, req.algorithm, req.passphrase)
        return rec.public_json()

    @app.post("/api/keys/{key_id}/revoke")
    def revoke(key_id: str, req: Revoke) -> dict:
        return ks.revoke(key_id, req.reason or "revoked by the user").public_json()

    @app.post("/api/sign")
    async def sign(req: SignReq) -> dict:
        msg = _unb64(req.message_b64, "message")
        sig = await run_in_threadpool(ks.sign, req.key_id, req.passphrase, msg, req.context.encode("utf-8"))
        return {"signature_b64": _b64(sig), "bytes": len(sig), "algorithm": ks.get(req.key_id).algorithm}

    @app.post("/api/verify")
    async def verify(req: VerifyReq) -> dict:
        msg, sig = _unb64(req.message_b64, "message"), _unb64(req.signature_b64, "signature")
        revoked = None
        if req.key_id:
            rec = ks.get(req.key_id)
            algorithm, pk, revoked = rec.algorithm, rec.public_key, rec.revoked
        else:
            if not (req.algorithm and req.public_key_b64):
                raise HTTPException(422, "give key_id, or algorithm and public_key_b64")
            algorithm, pk = req.algorithm, _unb64(req.public_key_b64, "public key")
        valid = await run_in_threadpool(ks.verify, algorithm, pk, msg, sig, req.context.encode("utf-8"))
        return {"valid": valid, "algorithm": algorithm, "key_revoked": revoked}

    @app.post("/api/encrypt")
    async def encrypt(req: EncryptReq) -> dict:
        env = await run_in_threadpool(ks.encrypt, req.key_id, _unb64(req.plaintext_b64, "plaintext"), req.aad.encode())
        return {k: _b64(getattr(env, k)) for k in ("ephemeral_public_key", "mlkem_ciphertext", "nonce", "tag", "ciphertext")}

    @app.post("/api/decrypt")
    async def decrypt(req: DecryptReq):
        e = req.envelope
        env = crypto.Envelope(*(_unb64(getattr(e, k), k) for k in
                                ("ephemeral_public_key", "mlkem_ciphertext", "nonce", "tag", "ciphertext")))
        try:
            pt = await run_in_threadpool(ks.decrypt, req.key_id, req.passphrase, env, req.aad.encode())
        except crypto.AuthenticationFailed:
            return JSONResponse({"error": "refused: the envelope was changed, or it was made for another key",
                                 "authenticated": False}, status_code=400)
        return {"plaintext_b64": _b64(pt), "authenticated": True}

    # ------------------------------------------------------------ scanner
    @app.post("/api/scan")
    def scan(req: ScanReq) -> dict:
        from ..scanner import scan_text
        return scan_text(req.text, PurePath(req.filename).name or "snippet.txt").to_json()

    # ------------------------------------------------------------ bitcoin
    @app.post("/api/bitcoin/address")
    def address(req: AddressReq) -> dict:
        from ..bitcoin.addresses import classify
        return classify(req.address).__dict__

    @app.post("/api/bitcoin/p2mr")
    def p2mr_output(req: TreeReq) -> dict:
        from ..bitcoin import p2mr
        out = p2mr.output(req.script_tree, hrp=req.hrp)
        return {"merkle_root": out.merkle_root.hex(), "script_pubkey": out.script_pubkey.hex(), "address": out.address,
                "leaves": [{"id": lf.id, "leaf_version": lf.leaf_version, "leaf_hash": lf.leaf_hash.hex(),
                            "control_block": out.control_block(lf).hex()} for lf in out.leaves]}

    @app.post("/api/bitcoin/dual/sign")
    async def dual_sign(req: DualSignReq) -> dict:
        from ..bitcoin import dualsig
        if req.algorithm not in dualsig.ALGORITHMS:
            raise HTTPException(422, f"algorithm must be one of {', '.join(dualsig.ALGORITHMS)}")
        key = await run_in_threadpool(dualsig.new_key, req.algorithm)
        sighash = crypto.sha256(req.message.encode("utf-8"))
        parts = await run_in_threadpool(dualsig.sign, key, sighash)
        return {"algorithm": req.algorithm, "sighash": sighash.hex(), "xonly": key.xonly.hex(),
                "pqc_public_key": _b64(key.pqc_public), "commitment": key.commitment.hex(),
                "schnorr_signature": parts["schnorr_signature"].hex(), "pqc_signature": _b64(parts["pqc_signature"]),
                "sizes": dualsig.sizes(req.algorithm),
                "note": "keys are generated for this request and not kept; the post-quantum key is independent of the Schnorr key"}

    @app.post("/api/bitcoin/dual/verify")
    async def dual_verify(req: DualVerifyReq) -> dict:
        from ..bitcoin import dualsig
        if req.algorithm not in dualsig.ALGORITHMS:
            raise HTTPException(422, "unknown algorithm")
        h = bytes.fromhex
        return await run_in_threadpool(dualsig.verify, req.algorithm, h(req.xonly), _unb64(req.pqc_public_key, "key"),
                                       h(req.commitment), h(req.sighash), h(req.schnorr_signature),
                                       _unb64(req.pqc_signature, "signature"))

    return app, token
