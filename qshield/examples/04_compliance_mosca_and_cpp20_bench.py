"""Example 04: Compliance Assessment (NIST IR 8547 / CNSA 2.0), Mosca HNDL & C++20 Benchmarks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qshield.config import QShieldSettings
from qshield.server.app import build_container


def main() -> int:
    cfg = QShieldSettings(db_url="sqlite:///:memory:", workspace_root=ROOT, auto_seed=True)
    container = build_container(cfg)
    try:
        # 1. Mosca X + Y > Z HNDL risk & compliance assessment
        assess = container.compliance.assess(
            data_shelf_life_years=12.0,
            migration_years=3.0,
            crqc_horizon_years=10.0,
            org_sector="核心银行支付与清结算",
        )
        assert assess["mosca"]["hndl_at_risk"] is True
        assert len(assess["frameworks"]) == 3
        assert len(assess["threat_matrix"]) >= 8

        # 2. TLS 1.3 Classical vs Hybrid PQC Handshake comparison
        tls = container.gateway.analyze_tls_handshake(iterations=20, mtu_bytes=1500)
        assert len(tls["profiles"]) == 3

        # 3. C++20 PQC Benchmark Suite
        bench = container.core.run_benchmark_suite(iterations=30, include_slh_dsa=True)
        assert len(bench["results"]) >= 7

        print(
            json.dumps(
                {
                    "example": "04_compliance_mosca_and_cpp20_bench",
                    "native_cpp20": container.core.loaded,
                    "readiness_score": assess["readiness_score"],
                    "mosca_urgency": assess["mosca"]["urgency_level"],
                    "tls_profiles_measured": len(tls["profiles"]),
                    "benchmark_algorithms": [r["algorithm"] for r in bench["results"]],
                    "total_bench_ms": bench["total_elapsed_ms"],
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
