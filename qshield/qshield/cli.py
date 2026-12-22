"""Command-line interface for 量盾 QShield PQC Enterprise (``python -m qshield``)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from qshield import __product__, __version__
from qshield.config import QShieldSettings
from qshield.server.app import build_container, create_app


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    cfg = QShieldSettings.from_env()
    host = args.host or cfg.host
    port = args.port or cfg.port
    merged = QShieldSettings(
        host=host,
        port=port,
        db_url=cfg.db_url,
        workspace_root=cfg.workspace_root,
        web_dist_dir=cfg.web_dist_dir,
        dll_path=cfg.dll_path,
        auto_seed=cfg.auto_seed,
    )
    app = create_app(merged)
    print(f"[QShield] 启动 {__product__} v{__version__} -> http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
    return 0


def _cmd_doctor(_args: argparse.Namespace) -> int:
    container = build_container()
    try:
        core_info = container.core.core_info()
        kats = container.core.run_kat_self_tests()
        audit = container.kms.verify_audit_chain()
        keys = container.kms.list_keys()
        certs = container.pki.list_certificates()
        btc_kat = container.bitcoin.kat_report()
        web_ok = (container.settings.web_dist_dir / "index.html").exists()
        engines_ok = core_info["loaded"] and core_info["engines_ready"] == core_info["engines_total"]

        report = {
            "product": __product__,
            "version": __version__,
            "status": "healthy" if (engines_ok and all(t["passed"] for t in kats) and audit["valid"]) else "degraded",
            "native_core": {
                "loaded": core_info["loaded"],
                "engines_ready": core_info["engines_ready"],
                "engines_total": core_info["engines_total"],
                "simd_isa": core_info["simd_isa"],
                "dll_path": core_info["dll_path"],
            },
            "bitcoin_engine_kats": {
                "loaded": container.bitcoin.loaded,
                "kats_passed": btc_kat["passed"],
                "kats_total": btc_kat["total"],
                "all_passed": container.bitcoin.loaded and btc_kat["total"] > 0 and btc_kat["passed"] == btc_kat["total"],
            },
            "kat_self_tests": kats,
            "kms_keys": len(keys),
            "pki_certs": certs["total"],
            "audit_chain_valid": audit["valid"],
            "web_dist_ready": web_ok,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["status"] == "healthy" else 1
    finally:
        container.db.close()


def _cmd_scan(args: argparse.Namespace) -> int:
    container = build_container()
    try:
        target = Path(args.path)
        report = container.scanner.scan_arbitrary_path_cli(target, max_files=args.max_files)
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            ext = out_path.suffix.lower()
            if ext == ".csv":
                out_path.write_text(container.scanner.export_csv(report), encoding="utf-8")
            elif ext == ".md":
                out_path.write_text(container.scanner.export_markdown(report), encoding="utf-8")
            else:
                cbom = container.scanner.export_cyclonedx(report)
                out_path.write_text(json.dumps(cbom, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[QShield] 已导出 CBOM 报告至：{out_path.resolve()}")
        print(
            json.dumps(
                {
                    "scan_id": report["scan_id"],
                    "target": report["target"],
                    "files_scanned": report["files_scanned"],
                    "lines_scanned": report["lines_scanned"],
                    "hndl_risk_score": report["hndl_risk_score"],
                    "summary": report["summary"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    finally:
        container.db.close()


def _cmd_bench(args: argparse.Namespace) -> int:
    container = build_container()
    try:
        bench = container.core.run_benchmark_suite(iterations=args.iterations, include_slh_dsa=not args.skip_slh)
        if container.bitcoin.loaded:
            bench["bitcoin_p2qrh_bench"] = container.bitcoin.bench(iterations=min(args.iterations, 200))
        print(json.dumps(bench, ensure_ascii=False, indent=2))
        return 0
    finally:
        container.db.close()


def _cmd_demo(_args: argparse.Namespace) -> int:
    container = build_container()
    try:
        print(f"=== {__product__} v{__version__} 全链路端到端演练 ===")
        # 1. Hybrid Envelope Encrypt + Decrypt + Tamper Reject
        enc = container.gateway.envelope_encrypt(
            plaintext='{"order_id":"TX-2026-8891","amount":1280000,"currency":"CNY"}',
            aad="tenant=fin-core|env=prod",
        )
        ok_dec, dec_res = container.gateway.envelope_decrypt(
            key_id=enc["key_id"],
            key_version=enc["key_version"],
            aad="tenant=fin-core|env=prod",
            envelope=enc["envelope"],
        )
        ok_tamper, tamper_res = container.gateway.envelope_decrypt(
            key_id=enc["key_id"],
            key_version=enc["key_version"],
            aad="tenant=fin-core|env=prod",
            envelope=enc["envelope"],
            tamper_byte_index=0,
            tamper_target="ciphertext",
        )
        # 2. ML-DSA-65 Sign + Verify + Tamper Reject
        sig = container.gateway.sign_message("QShield Release Artifact SHA3 Manifest v2.0", algorithm="ML-DSA-65")
        ver_ok = container.gateway.verify_message(
            message="QShield Release Artifact SHA3 Manifest v2.0",
            signature_b64=sig["signature_b64"],
            key_id=sig["key_id"],
        )
        ver_bad = container.gateway.verify_message(
            message="QShield Release Artifact SHA3 Manifest v2.0 [TAMPERED]",
            signature_b64=sig["signature_b64"],
            key_id=sig["key_id"],
        )
        # 3. 3-Tier PQC PKI Chain Verification & Audit Hash Chain
        certs = container.pki.list_certificates()["items"]
        leaf = next(c for c in certs if c["tier"] == "LEAF")
        chain_res = container.pki.verify_chain(leaf["cert_id"])

        # 4. Bitcoin secp256k1 / BIP-340 / BIP-360 P2QRH Hybrid Migration + 1-Bit Tamper Interception
        btc_audit = container.bitcoin.audit_utxos()
        btc_mig_ok = container.bitcoin.hybrid_migrate(
            utxo_txid="0437cd7f8525ceed2324359c2d0ba26006d92d856a9c20fa0241106ee5a597c9",
            vout=0,
            amount_btc=50.0,
            destination_type="P2QRH-ML-DSA-65",
            tamper_mode="none",
        )
        btc_mig_tamper = container.bitcoin.hybrid_migrate(
            utxo_txid="0437cd7f8525ceed2324359c2d0ba26006d92d856a9c20fa0241106ee5a597c9",
            vout=0,
            amount_btc=50.0,
            destination_type="P2QRH-ML-DSA-65",
            tamper_mode="pqc_sig",
        )
        audit_res = container.kms.verify_audit_chain()

        summary = {
            "native_cpp20": container.core.loaded,
            "engines_ready": container.core.core_info()["engines_ready"],
            "hybrid_envelope_decrypt_ok": ok_dec and dec_res["verified"],
            "hybrid_envelope_tamper_rejected": (not ok_tamper) and (not tamper_res["verified"]),
            "mldsa65_verify_ok": ver_ok["verified"],
            "mldsa65_tamper_rejected": not ver_bad["verified"],
            "pki_3tier_chain_valid": chain_res["valid"],
            "bitcoin_utxo_audited_btc": btc_audit["summary"]["total_btc"],
            "bitcoin_p2qrh_hybrid_verify_ok": btc_mig_ok["overall_verified"],
            "bitcoin_p2qrh_tamper_intercepted": btc_mig_tamper["tamper_intercepted"] and not btc_mig_tamper["overall_verified"],
            "kms_sha256_audit_chain_valid": audit_res["valid"],
            "kms_audit_entries": audit_res["entries_checked"],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        passed = all(
            [
                summary["hybrid_envelope_decrypt_ok"],
                summary["hybrid_envelope_tamper_rejected"],
                summary["mldsa65_verify_ok"],
                summary["mldsa65_tamper_rejected"],
                summary["pki_3tier_chain_valid"],
                summary["bitcoin_p2qrh_hybrid_verify_ok"],
                summary["bitcoin_p2qrh_tamper_intercepted"],
                summary["kms_sha256_audit_chain_valid"],
            ]
        )
        return 0 if passed else 1
    finally:
        container.db.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qshield",
        description=f"{__product__} v{__version__} 命令行管理工具",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", help="启动 QShield 企业级 API 与控制台服务")
    p_serve.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    p_serve.add_argument("--port", type=int, default=8788, help="监听端口（默认 8788）")
    p_serve.set_defaults(func=_cmd_serve)

    p_doc = sub.add_parser("doctor", help="检查 C++20 密码内核、NIST 自检、审计链与数据库状态")
    p_doc.set_defaults(func=_cmd_doctor)

    p_scan = sub.add_parser("scan", help="扫描指定文件或目录的密码资产并生成 CBOM 报告")
    p_scan.add_argument("path", help="目标文件或目录路径")
    p_scan.add_argument("--out", default="", help="导出路径（.json=CycloneDX 1.6 / .csv / .md）")
    p_scan.add_argument("--max-files", type=int, default=250, help="最大扫描文件数")
    p_scan.set_defaults(func=_cmd_scan)

    p_bench = sub.add_parser("bench", help="执行 7 引擎 C++20 抗量子与比特币混合签名性能基准测试")
    p_bench.add_argument("--iterations", type=int, default=100, help="每项基准迭代次数")
    p_bench.add_argument("--skip-slh", action="store_true", help="跳过较耗时的 SLH-DSA 基准")
    p_bench.set_defaults(func=_cmd_bench)

    p_demo = sub.add_parser("demo", help="运行混合信封、ML-DSA 签章、三级 PKI 与审计链端到端演练")
    p_demo.set_defaults(func=_cmd_demo)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
