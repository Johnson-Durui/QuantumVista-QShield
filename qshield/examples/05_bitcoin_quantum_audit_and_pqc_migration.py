"""Example 05: Bitcoin secp256k1 / BIP-340 Quantum Exposure Audit & BIP-360 P2QRH Hybrid PQC Migration."""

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
        # 1. C++20 Engine 7 Native KAT Self-Test & Witness Capacity Matrix
        status = container.bitcoin.status()
        assert status["engine_loaded"] is True
        assert status["all_passed"] is True
        assert status["kats_total"] >= 50
        assert status["kats_passed"] == status["kats_total"]

        # 2. All-Format Bitcoin Address Derivation & On-Chain Public Key Exposure Analysis
        keygen = container.bitcoin.keygen_addresses(
            private_key_hex="0000000000000000000000000000000000000000000000000000000000000001",
            pqc_alg="ML-DSA-65",
        )
        fmt_map = {f["format_id"]: f for f in keygen["formats"]}
        assert set(fmt_map) == {"P2PK", "P2PKH", "P2WPKH", "P2TR", "P2QRH"}
        assert fmt_map["P2PKH"]["address_or_script"] == "1BgGZ9tcN4rm9KBzDn7KprQz87SZ26SAMH"
        assert fmt_map["P2WPKH"]["address_or_script"] == "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"
        assert fmt_map["P2PK"]["pubkey_exposed_at_rest"] is True
        assert fmt_map["P2TR"]["pubkey_exposed_at_rest"] is True
        assert fmt_map["P2QRH"]["risk_level"] == "SAFE"

        # 3. 6-UTXO Portfolio Quantum Audit & 600s Poisson Mempool RBF Sniping Simulation
        audit = container.bitcoin.audit_utxos(qpu_shor_time_sec=420.0, mempool_congestion_multiplier=1.0)
        summary = audit["summary"]
        assert summary["total_btc"] == 321.7
        assert summary["at_rest_vulnerable_btc"] == 151.7
        assert summary["mempool_snipe_vulnerable_btc"] == 120.0
        assert summary["quantum_safe_btc"] == 50.0
        assert 0.49 < summary["mempool_snipe_probability"] < 0.50

        # 4. BIP-360 / P2QRH Dual Hybrid Witness Migration + 1-Bit Tamper Interception Drills
        block9_txid = "0437cd7f8525ceed2324359c2d0ba26006d92d856a9c20fa0241106ee5a597c9"
        mig_mldsa65 = container.bitcoin.hybrid_migrate(
            utxo_txid=block9_txid,
            vout=0,
            amount_btc=50.0,
            destination_type="P2QRH-ML-DSA-65",
            tamper_mode="none",
        )
        assert mig_mldsa65["overall_verified"] is True
        assert mig_mldsa65["classical_verified"] is True
        assert mig_mldsa65["pqc_verified"] is True

        mig_slh = container.bitcoin.hybrid_migrate(
            utxo_txid=block9_txid,
            vout=0,
            amount_btc=50.0,
            destination_type="P2QRH-SLH-DSA-128s",
            tamper_mode="none",
        )
        assert mig_slh["overall_verified"] is True

        tamper_results: dict[str, str | None] = {}
        for mode in ("classical_sig", "pqc_sig", "sighash"):
            res = container.bitcoin.hybrid_migrate(
                utxo_txid=block9_txid,
                vout=0,
                amount_btc=50.0,
                destination_type="P2QRH-ML-DSA-65",
                tamper_mode=mode,
            )
            assert res["overall_verified"] is False
            assert res["tamper_intercepted"] is True
            tamper_results[mode] = res["error_code"]

        print(
            json.dumps(
                {
                    "example": "05_bitcoin_quantum_audit_and_pqc_migration",
                    "engine": status["engine_name"],
                    "kats": f"{status['kats_passed']}/{status['kats_total']}",
                    "derived_addresses": {k: v["address_or_script"][:44] for k, v in fmt_map.items()},
                    "utxo_audit_summary": summary,
                    "p2qrh_mldsa65_vbytes": mig_mldsa65["weight_metrics"]["hybrid_vbytes"],
                    "p2qrh_slhdsa128s_vbytes": mig_slh["weight_metrics"]["hybrid_vbytes"],
                    "tamper_interceptions": tamper_results,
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
