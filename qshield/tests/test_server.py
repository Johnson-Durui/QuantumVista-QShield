"""The local API's safety rules."""

import base64
import io
import re
import sys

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


def b64(data):
    return base64.b64encode(data).decode()


def test_every_route_answers_a_correct_request(qshield_home):
    """Each route once with a valid request. A new route without an example here fails the test."""
    app, _ = create_app(port=8788, token=TOKEN, keystore=KeyStore())
    api, tried = TestClient(app, base_url="http://127.0.0.1:8788", headers=auth()), set()

    def call(method, path, body=None, **names):
        tried.add((method, path))
        r = api.request(method, path.format(**names), json=body)
        assert r.status_code == 200, (path, r.text)
        return r.json()

    call("GET", "/api/health")
    assert call("POST", "/api/conformance/quick")["failed"] == 0
    key = call("POST", "/api/keys", {"label": "s", "algorithm": "ML-DSA-44", "passphrase": "passphrase-123"})["id"]
    box = call("POST", "/api/keys", {"label": "b", "algorithm": "QSENV1", "passphrase": "passphrase-123"})["id"]
    assert {k["id"] for k in call("GET", "/api/keys")["keys"]} == {key, box}
    sig = call("POST", "/api/sign", {"key_id": key, "passphrase": "passphrase-123", "message_b64": b64(b"m")})
    assert call("POST", "/api/verify", {"key_id": key, "message_b64": b64(b"m"), "signature_b64": sig["signature_b64"]})["valid"]
    env = call("POST", "/api/encrypt", {"key_id": box, "plaintext_b64": b64(b"secret")})
    opened = call("POST", "/api/decrypt", {"key_id": box, "passphrase": "passphrase-123", "envelope": env})
    assert opened["plaintext_b64"] == b64(b"secret")
    code = "from cryptography.hazmat.primitives.asymmetric import rsa\nkey = rsa.generate_private_key(65537, 2048)\n"
    found = call("POST", "/api/scan", {"text": code, "filename": "home/me/app.py"})
    assert {f["file"] for f in found["findings"]} == {"app.py"} and "RSA" in str(found["findings"])
    address = call("POST", "/api/bitcoin/p2mr", {"script_tree": {"script": "51"}})["address"]
    assert address.startswith("bc1z") and call("POST", "/api/bitcoin/address", {"address": address})
    dual = call("POST", "/api/bitcoin/dual/sign", {"message": "m"})
    fields = ("algorithm", "xonly", "pqc_public_key", "commitment", "sighash", "schnorr_signature", "pqc_signature")
    assert call("POST", "/api/bitcoin/dual/verify", {k: dual[k] for k in fields})
    assert call("POST", "/api/keys/{key_id}/revoke", {}, key_id=key)["revoked"]
    assert tried == {(m, r.path) for r in app.routes if r.path.startswith("/api/") for m in r.methods - {"HEAD"}}


@pytest.mark.parametrize("tree", [
    {"leafVersion": 192}, {"script": 5}, {"script": "zz"}, {"script": None}, {"script": "51", "leafVersion": None},
    {"script": "51", "leafVersion": 192.5}, {"script": "51", "leafVersion": 193}, {"script": "51", "id": []}, [], "51", 7, None,
    [{"script": "51"}], [{"script": "51"}, {}]])
def test_a_malformed_script_tree_is_a_bad_request(qshield_home, tree):
    app, _ = create_app(port=8788, token=TOKEN, keystore=KeyStore())
    api = TestClient(app, base_url="http://127.0.0.1:8788", headers=auth(), raise_server_exceptions=False)
    r = api.post("/api/bitcoin/p2mr", json={"script_tree": tree})
    assert r.status_code == 400 and r.json()["error"], r.text


def test_remote_clients_reach_a_server_opened_to_the_network(qshield_home):
    """--allow-remote --host 0.0.0.0: the Host header then names one of this computer's addresses."""
    for listen, header in (("0.0.0.0", "192.168.1.20:8788"), ("::", "[fd00::5]:8788"), ("fd00::5", "[fd00::5]:8788"),
                           ("0.0.0.0", "127.0.0.1:8788"), ("192.168.1.20", "192.168.1.20:8788")):
        app, _ = create_app(host=listen, port=8788, token=TOKEN, keystore=KeyStore())
        api = TestClient(app, base_url="http://127.0.0.1:8788")
        assert api.get("/api/health", headers={"host": header}).status_code == 200, (listen, header)
        # a name an attacker can point at this computer stays refused, and so does a page from elsewhere
        assert api.get("/api/health", headers={"host": "attacker.example"}).status_code == 400
        assert api.get("/api/keys", headers={"host": header}).status_code == 401
        body = {"algorithm": "ML-DSA-44", "passphrase": "passphrase-123"}
        assert api.post("/api/keys", headers=auth(host=header, origin="http://attacker.example"), json=body).status_code == 403
        assert api.post("/api/keys", headers=auth(host=header, origin=f"http://{header}"), json=body).status_code == 200
    app, _ = create_app(host="192.168.1.20", port=8788, token=TOKEN, keystore=KeyStore())
    assert TestClient(app).get("/api/health", headers={"host": "192.168.1.21:8788"}).status_code == 400


def test_every_address_that_serve_prints_exists(qshield_home, monkeypatch, capsys):
    from qshield.cli import main
    uvicorn, started = pytest.importorskip("uvicorn"), {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: started.update(app=app, **kw))
    assert main(["serve"]) == 0
    addresses = re.findall(r"http://[^\s)]+", capsys.readouterr().out)
    assert addresses and started["host"] == "127.0.0.1"
    for address in addresses:
        assert TestClient(started["app"], base_url="http://127.0.0.1:8788").get(address).status_code == 200, address


def test_the_token_is_there_before_the_server_starts(qshield_home, monkeypatch):
    """Started by another program, the output is a file or a pipe: what is not flushed stays invisible."""
    from qshield.cli import main
    uvicorn, seen = pytest.importorskip("uvicorn"), {}

    class Output(io.StringIO):
        flushed = ""

        def flush(self):
            self.flushed = self.getvalue()

    monkeypatch.setattr(sys, "stdout", Output())
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(text=sys.stdout.flushed))
    assert main(["serve"]) == 0
    assert "X-QShield-Token: " in seen["text"]


def test_serve_refuses_a_public_address(monkeypatch, capsys):
    from qshield.cli import main
    monkeypatch.setattr(pytest.importorskip("uvicorn"), "run", lambda *a, **kw: pytest.fail("the server was started"))
    for address in ("0.0.0.0", "::", "192.168.1.20"):
        assert main(["serve", "--host", address]) == 2
        assert "--allow-remote" in capsys.readouterr().err
