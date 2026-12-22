"""The local API's safety rules."""

import base64

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from qshield.keystore import KeyStore  # noqa: E402
from qshield.server.app import create_app  # noqa: E402

TOKEN = "test-token-123"


@pytest.fixture()
def client(qshield_home):
    app, _ = create_app(port=8788, token=TOKEN, keystore=KeyStore())
    return TestClient(app, base_url="http://127.0.0.1:8788")


def auth(**extra):
    return {"x-qshield-token": TOKEN, **extra}


def test_health_needs_no_token_and_shows_no_path(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    text = r.text.lower()
    assert "users" not in text and ":\\\\" not in text and "/home/" not in text


def test_every_other_api_call_needs_the_token(client):
    assert client.get("/api/keys").status_code == 401
    assert client.get("/api/keys", headers={"x-qshield-token": "wrong"}).status_code == 401
    assert client.get("/api/keys", headers=auth()).status_code == 200


def test_foreign_host_header_is_refused(client):
    r = client.get("/api/health", headers={"host": "attacker.example"})
    assert r.status_code == 400


def test_cross_origin_writes_are_refused_and_no_cors_headers(client):
    r = client.post("/api/keys", headers=auth(origin="https://evil.example"),
                    json={"algorithm": "ML-DSA-44", "passphrase": "passphrase-123"})
    assert r.status_code == 403
    r = client.get("/api/keys", headers=auth(origin="https://evil.example"))
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}
    r = client.options("/api/keys", headers={"origin": "https://evil.example", "access-control-request-method": "POST"})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}


def test_sign_verify_and_tamper_through_the_api(client):
    key = client.post("/api/keys", headers=auth(origin="http://127.0.0.1:8788"),
                      json={"label": "t", "algorithm": "ML-DSA-44", "passphrase": "passphrase-123"}).json()
    msg = base64.b64encode(b"hello").decode()
    sig = client.post("/api/sign", headers=auth(),
                      json={"key_id": key["id"], "passphrase": "passphrase-123", "message_b64": msg}).json()
    ok = client.post("/api/verify", headers=auth(),
                     json={"key_id": key["id"], "message_b64": msg, "signature_b64": sig["signature_b64"]}).json()
    assert ok["valid"] is True
    raw = bytearray(base64.b64decode(sig["signature_b64"]))
    raw[0] ^= 1
    bad = client.post("/api/verify", headers=auth(),
                      json={"key_id": key["id"], "message_b64": msg, "signature_b64": base64.b64encode(raw).decode()}).json()
    assert bad["valid"] is False
    wrong = client.post("/api/sign", headers=auth(),
                        json={"key_id": key["id"], "passphrase": "not-the-one", "message_b64": msg})
    assert wrong.status_code == 403


def test_changed_envelope_is_refused_not_decrypted(client):
    key = client.post("/api/keys", headers=auth(),
                      json={"algorithm": "QSENV1", "passphrase": "passphrase-123"}).json()
    env = client.post("/api/encrypt", headers=auth(),
                      json={"key_id": key["id"], "plaintext_b64": base64.b64encode(b"secret").decode()}).json()
    ct = bytearray(base64.b64decode(env["ciphertext"]))
    ct[0] ^= 1
    env["ciphertext"] = base64.b64encode(ct).decode()
    r = client.post("/api/decrypt", headers=auth(), json={"key_id": key["id"], "passphrase": "passphrase-123", "envelope": env})
    assert r.status_code == 400 and r.json()["authenticated"] is False and "plaintext_b64" not in r.json()


def test_unknown_fields_are_rejected(client):
    r = client.post("/api/scan", headers=auth(), json={"text": "x", "qasm": "oops"})
    assert r.status_code == 422
