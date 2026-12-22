"""Example 01: CBOM Cryptographic Asset Scanner, Cert Inspector & CycloneDX 1.6 Export."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qshield.config import QShieldSettings
from qshield.scanner.rules import CERT_PRESETS, SNIPPET_PRESETS
from qshield.server.app import build_container


def main() -> int:
    cfg = QShieldSettings(
        db_url="sqlite:///:memory:",
        workspace_root=ROOT,
        auto_seed=True,
    )
    container = build_container(cfg)
    try:
        # 1. Scan enterprise Nginx TLS preset
        preset = SNIPPET_PRESETS[0]
        report = container.scanner.scan_snippet(
            filename=preset["filename"],
            language=preset["language"],
            content=preset["content"],
            persist=True,
        )
        # 2. Scan real workspace files
        ws_report = container.scanner.scan_workspace(target_subdir="examples", max_files=20, persist=True)
        # 3. Export CycloneDX 1.6 CBOM JSON + CSV + Markdown
        cbom = container.scanner.export_cyclonedx(report)
        csv_text = container.scanner.export_csv(report)
        md_text = container.scanner.export_markdown(report)
        # 4. Inspect both legacy RSA-2048 cert and QShield ML-DSA-65 cert
        rsa_cert = container.scanner.inspect_cert(CERT_PRESETS[0]["pem_text"])
        pqc_cert = container.scanner.inspect_cert(CERT_PRESETS[1]["pem_text"])

        assert cbom["bomFormat"] == "CycloneDX" and cbom["specVersion"] == "1.6"
        assert report["summary"]["critical"] >= 1
        assert len(csv_text.splitlines()) >= 2
        assert "# 量盾 QShield PQC 密码资产（CBOM）迁移审计报告" in md_text
        assert rsa_cert["quantum_vulnerable"] is True
        assert pqc_cert["quantum_vulnerable"] is False

        print(
            json.dumps(
                {
                    "example": "01_cbom_scanner_and_cyclonedx",
                    "snippet_findings": report["summary"],
                    "snippet_hndl_score": report["hndl_risk_score"],
                    "workspace_files_scanned": ws_report["files_scanned"],
                    "cyclonedx_components": len(cbom["components"]),
                    "rsa_cert_risk": rsa_cert["quantum_risk"],
                    "pqc_cert_risk": pqc_cert["quantum_risk"],
                    "status": "PASS",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    finally:
        container.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
