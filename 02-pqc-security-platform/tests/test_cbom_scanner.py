"""Tests for CBOM Cryptography Asset Scanner, Path-Traversal Guard, Cert Inspector & Exporters."""

from __future__ import annotations

import csv
import io
import json

import pytest

from qshield.scanner.rules import CERT_PRESETS, SNIPPET_PRESETS
from tests.conftest import InProcessASGIClient


def test_scanner_presets_endpoint(client: InProcessASGIClient) -> None:
    resp = client.get("/api/v1/scanner/presets")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["snippets"]) >= 3
    assert len(data["certs"]) >= 2


def test_scan_snippet_detects_critical_high_medium_safe(client: InProcessASGIClient) -> None:
    code = "\n".join(
        [
            "ssl_protocols TLSv1.1 TLSv1.2;",
            "key = rsa.generate_private_key(public_exponent=65537, key_size=2048)",
            "ec_key = ec.generate_private_key(ec.SECP256R1())",
            "h1 = hashlib.sha1(b'x'); h2 = hashlib.md5(b'y')",
            "cipher = 'AES-128-GCM'",
            "pqc = 'X25519MLKEM768 ML-DSA-65 SLH-DSA-SHAKE-128f AES-256-GCM SHA3-256'",
        ]
    )
    resp = client.post(
        "/api/v1/scanner/scan-snippet",
        json={"filename": "mixed_crypto.py", "language": "python", "content": code},
    )
    assert resp.status_code == 200
    report = resp.json()
    assert report["summary"]["critical"] >= 3
    assert report["summary"]["high"] >= 1
    assert report["summary"]["medium"] >= 2
    assert report["summary"]["safe"] >= 4
    assert 10.0 <= report["hndl_risk_score"] <= 99.0
    for fnd in report["findings"]:
        assert fnd["file_path"] == "mixed_crypto.py"
        assert fnd["line"] >= 1
        assert fnd["patch_before"]
        assert fnd["patch_after"]


@pytest.mark.parametrize("preset_idx", [0, 1, 2])
def test_scan_all_enterprise_presets(client: InProcessASGIClient, preset_idx: int) -> None:
    preset = SNIPPET_PRESETS[preset_idx]
    resp = client.post(
        "/api/v1/scanner/scan-snippet",
        json={"filename": preset["filename"], "language": preset["language"], "content": preset["content"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"]["total"] >= 3


def test_scan_workspace_real_directory(client: InProcessASGIClient) -> None:
    resp = client.post("/api/v1/scanner/scan-workspace", json={"target_subdir": "examples", "max_files": 20})
    assert resp.status_code == 200
    body = resp.json()
    assert body["source_type"] == "workspace"
    assert body["files_scanned"] >= 4
    assert body["lines_scanned"] > 50


@pytest.mark.parametrize(
    "bad_path",
    [
        "../01-quantum-cloud-platform",
        "..\\..\\Windows\\System32",
        "C:\\Windows\\System32",
        "/etc/passwd",
        "qshield/../../secret",
        "examples\x00evil",
    ],
)
def test_scan_workspace_blocks_path_traversal(client: InProcessASGIClient, bad_path: str) -> None:
    resp = client.post("/api/v1/scanner/scan-workspace", json={"target_subdir": bad_path, "max_files": 10})
    assert resp.status_code == 400
    assert "禁止" in resp.json()["detail"] or "超出" in resp.json()["detail"]


def test_scan_workspace_missing_subdir_returns_404(client: InProcessASGIClient) -> None:
    resp = client.post("/api/v1/scanner/scan-workspace", json={"target_subdir": "nonexistent_dir_xyz"})
    assert resp.status_code == 404


def test_scan_persistence_and_exports(client: InProcessASGIClient) -> None:
    preset = SNIPPET_PRESETS[1]
    create_resp = client.post(
        "/api/v1/scanner/scan-snippet",
        json={"filename": preset["filename"], "content": preset["content"]},
    )
    assert create_resp.status_code == 200
    scan_id = create_resp.json()["scan_id"]

    # List & Detail
    list_resp = client.get("/api/v1/scanner/scans")
    assert list_resp.status_code == 200
    assert any(item["scan_id"] == scan_id for item in list_resp.json()["items"])

    detail_resp = client.get(f"/api/v1/scanner/scans/{scan_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["scan_id"] == scan_id

    # CycloneDX 1.6 JSON Export
    cdx_resp = client.get(f"/api/v1/scanner/scans/{scan_id}/export?format=cyclonedx")
    assert cdx_resp.status_code == 200
    cbom = json.loads(cdx_resp.text)
    assert cbom["bomFormat"] == "CycloneDX"
    assert cbom["specVersion"] == "1.6"
    assert len(cbom["components"]) >= 3
    assert all(c["type"] == "cryptographic-asset" for c in cbom["components"])
    assert len(cbom["vulnerabilities"]) >= 1

    # RFC-4180 CSV Export
    csv_resp = client.get(f"/api/v1/scanner/scans/{scan_id}/export?format=csv")
    assert csv_resp.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_resp.text)))
    assert rows[0][0] == "scan_id"
    assert len(rows) >= 4

    # Markdown Export
    md_resp = client.get(f"/api/v1/scanner/scans/{scan_id}/export?format=markdown")
    assert md_resp.status_code == 200
    assert "```diff" in md_resp.text
    assert "量盾 QShield PQC" in md_resp.text

    # Invalid format rejected with 400
    bad_fmt = client.get(f"/api/v1/scanner/scans/{scan_id}/export?format=xml")
    assert bad_fmt.status_code == 400


def test_cert_inspector_rsa_pqc_ssh_and_invalid(client: InProcessASGIClient) -> None:
    # Legacy RSA-2048 X.509 PEM
    r_rsa = client.post("/api/v1/scanner/inspect-cert", json={"pem_text": CERT_PRESETS[0]["pem_text"]})
    assert r_rsa.status_code == 200
    d_rsa = r_rsa.json()
    assert d_rsa["valid_pem"] is True
    assert "RSA" in d_rsa["public_key_algorithm"]
    assert d_rsa["quantum_vulnerable"] is True
    assert d_rsa["quantum_risk"] == "CRITICAL"

    # QShield PQC ML-DSA-65 PEM
    r_pqc = client.post("/api/v1/scanner/inspect-cert", json={"pem_text": CERT_PRESETS[1]["pem_text"]})
    assert r_pqc.status_code == 200
    d_pqc = r_pqc.json()
    assert d_pqc["valid_pem"] is True
    assert d_pqc["public_key_algorithm"] == "ML-DSA-65"
    assert d_pqc["quantum_vulnerable"] is False
    assert d_pqc["quantum_risk"] == "SAFE"

    # OpenSSH Ed25519 public key
    ssh_pub = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIG5vbmV4aXN0ZW50ZGF0YTEyMzQ1Njc4OTAxMjM0NTY= ops@prod-bastion"
    r_ssh = client.post("/api/v1/scanner/inspect-cert", json={"pem_text": ssh_pub})
    assert r_ssh.status_code == 200
    d_ssh = r_ssh.json()
    assert d_ssh["valid_pem"] is True
    assert d_ssh["pem_type"] == "SSH PUBLIC KEY"
    assert d_ssh["quantum_risk"] == "HIGH"

    # Invalid PEM
    r_bad = client.post("/api/v1/scanner/inspect-cert", json={"pem_text": "not-a-valid-pem-block"})
    assert r_bad.status_code == 200
    assert r_bad.json()["valid_pem"] is False
