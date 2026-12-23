"""Local API: safety rules and the answers of each endpoint."""

import io
import re
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from quantumvista import QuantumCircuit, to_qasm2  # noqa: E402
from quantumvista.cli import main  # noqa: E402
from quantumvista.server import create_app  # noqa: E402
from quantumvista.verticals.shor_ecdlp import run_shor_ecdlp  # noqa: E402
from quantumvista.verticals.spin_models import heisenberg_chain  # noqa: E402

from numpy_reference import PAULI  # noqa: E402

BASE = "http://127.0.0.1:8765"
BELL = to_qasm2(QuantumCircuit(2).h(0).cx(0, 1))


@pytest.fixture
def client():
    app, token = create_app("127.0.0.1", 8765)
    c = TestClient(app, base_url=BASE)
    c.headers["x-quantumvista-token"] = token
    return c


def post(client, path, body, **headers):
    return client.post(path, json=body, headers=headers)


def test_health_needs_no_token_and_has_no_paths(client):
    r = TestClient(client.app, base_url=BASE).get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert str(Path.home()) not in r.text and "\\" not in r.text


def test_token_host_and_origin_rules(client):
    anonymous = TestClient(client.app, base_url=BASE)
    assert anonymous.post("/api/circuit/run", json={"qasm": BELL}).status_code == 401
    assert post(client, "/api/circuit/run", {"qasm": BELL}, **{"x-quantumvista-token": "wrong"}).status_code == 401
    assert post(client, "/api/circuit/run", {"qasm": BELL}, origin="http://evil.example").status_code == 403
    assert post(client, "/api/circuit/run", {"qasm": BELL}, origin=BASE).status_code == 200
    assert TestClient(client.app, base_url="http://evil.example:8765").get("/api/health").status_code == 400
    r = client.get("/api/health", headers={"origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_requests_are_checked(client):
    assert post(client, "/api/circuit/run", {}).status_code == 422
    assert post(client, "/api/circuit/run", {"qasm": BELL, "colour": 1}).status_code == 422
    assert post(client, "/api/circuit/run", {"qasm": BELL, "engine": "gpu"}).status_code == 422
    r = post(client, "/api/circuit/run", {"qasm": "qreg q[1]; warp q[0];"})
    assert r.status_code == 400 and "warp" in r.json()["error"]
    assert post(client, "/api/shor", {"p": 13}).status_code == 400
    assert post(client, "/api/qec/surface-code", {"distance": 4}).status_code == 400


def test_circuit_run(client):
    r = post(client, "/api/circuit/run", {"qasm": BELL}).json()
    assert r["probabilities"] == pytest.approx({"00": 0.5, "11": 0.5}, abs=1e-12)
    r = post(client, "/api/circuit/run", {"qasm": BELL, "engine": "density_matrix",
                                          "noise": {"readout_error": 0.02}}).json()
    assert 0.0 < r["probabilities"]["01"] < 0.05
    r = post(client, "/api/circuit/run", {"qasm": BELL, "engine": "stabilizer", "shots": 100}).json()
    assert set(r["counts"]) <= {"00", "11"}


def test_shor_by_secret_and_by_public_key(client):
    by_secret = post(client, "/api/shor", {"p": 43, "secret_d": 9, "register_bits": 6, "runs": 0}).json()
    lib = run_shor_ecdlp(43, 0, 7, None, 9, 6, runs=0)
    for key in ("success_probability_one_rounding", "success_probability_up_to_nine_candidates"):
        assert by_secret[key] == pytest.approx(lib[key], abs=1e-15)
    q = by_secret["curve"]["public_key"]
    by_key = post(client, "/api/shor", {"p": 43, "public_key": q, "register_bits": 6}).json()
    assert by_key["secret_d"] is None and by_key["recovered_d"] == 9
    assert by_key["success_probability_up_to_nine_candidates"] == pytest.approx(
        by_secret["success_probability_up_to_nine_candidates"], abs=1e-15)


def test_surface_code_memory(client):
    r = post(client, "/api/qec/surface-code", {"distance": 3, "p": 0.05, "trials": 4000, "seed": 1}).json()
    assert r["distance"] == 3 and r["physical_qubits"] == 17
    assert r["mwpm_ci95"][0] <= r["mwpm_logical_error_rate"] <= r["mwpm_ci95"][1]
    assert 0.0 < r["mwpm_logical_error_rate"] < 0.05


def test_spin_chain_energies(client):
    n = 8
    r = post(client, "/api/spin-chain", {"n": n, "jxy": 0.4, "jz": -0.6, "j2z": 0.2, "hx": 0.3}).json()
    h = np.zeros((2 ** n, 2 ** n))
    for pauli, coeff in heisenberg_chain(n, 0.4, -0.6, 0.2, 0.3).items():
        m = np.eye(1)
        for ch in pauli:
            m = np.kron(PAULI[ch], m)
        h += np.real(coeff * m)
    exact = np.unique(np.round(np.linalg.eigvalsh(h), 9))
    assert r["converged"][0] and r["ground_energy"] == pytest.approx(exact[0], abs=1e-8)
    assert r["eigenvalues"] == pytest.approx(list(exact[:len(r["eigenvalues"])]), abs=1e-7)


def test_root_says_what_this_is_and_no_files_are_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "johnson-durui.github.io/QuantumVista-QShield" in r.text and "/api/circuit/run" in r.text
    for path in ("/index.html", "/app.py", "/..%2fapp.py", "/api/nothing"):
        assert client.get(path).status_code == 404, path


def test_remote_clients_reach_a_server_opened_to_the_network():
    """--allow-remote --host 0.0.0.0: the Host header then names one of this computer's addresses."""
    for listen, header in (("0.0.0.0", "192.168.1.20:8765"), ("::", "[fd00::5]:8765"), ("fd00::5", "[fd00::5]:8765"),
                           ("[fd00::5]", "[fd00::5]:8765"), ("0.0.0.0", "127.0.0.1:8765"), ("192.168.1.20", "192.168.1.20:8765")):
        app, token = create_app(listen, 8765)
        api = TestClient(app, base_url=BASE)
        assert api.get("/api/health", headers={"host": header}).status_code == 200, (listen, header)
        assert api.get("/api/health", headers={"host": "attacker.example"}).status_code == 400
        send = {"host": header, "x-quantumvista-token": token}
        assert api.post("/api/circuit/run", json={"qasm": BELL}, headers={**send, "origin": "http://attacker.example"}).status_code == 403
        assert api.post("/api/circuit/run", json={"qasm": BELL}, headers={**send, "origin": f"http://{header}"}).status_code == 200
    app, _ = create_app("192.168.1.20", 8765)
    assert TestClient(app).get("/api/health", headers={"host": "192.168.1.21:8765"}).status_code == 400


def test_every_address_that_serve_prints_exists(monkeypatch, capsys):
    uvicorn, started = pytest.importorskip("uvicorn"), {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: started.update(app=app, **kw))
    assert main(["serve"]) == 0
    addresses = re.findall(r"http://[^\s)]+", capsys.readouterr().out)
    assert addresses and started["host"] == "127.0.0.1"
    for address in addresses:
        assert "#" not in address and TestClient(started["app"], base_url=BASE).get(address).status_code == 200, address


def test_serve_refuses_a_public_address(capsys):
    assert main(["serve", "--host", "0.0.0.0"]) == 2
    assert "--allow-remote" in capsys.readouterr().err


def test_the_token_is_there_before_the_server_starts(monkeypatch):
    """Started by another program, the output is a file or a pipe: what is not flushed stays invisible."""
    uvicorn, seen = pytest.importorskip("uvicorn"), {}

    class Output(io.StringIO):
        flushed = ""

        def flush(self):
            self.flushed = self.getvalue()

    monkeypatch.setattr(sys, "stdout", Output())
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(text=sys.stdout.flushed))
    assert main(["serve"]) == 0
    assert "x-quantumvista-token): " in seen["text"]
