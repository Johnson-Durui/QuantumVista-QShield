"""FastAPI application factory for 量盾 QShield PQC Enterprise v2.0."""

from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from qshield import __product__, __version__
from qshield.bitcoin.service import BitcoinQuantumService
from qshield.compliance.engine import ComplianceEngine
from qshield.config import QShieldSettings
from qshield.core.native_bridge import NativePQCCore, get_native_core
from qshield.db.session import DatabaseManager
from qshield.gateway.service import GatewayService
from qshield.kms.service import KMSService
from qshield.pki.service import PKIService
from qshield.scanner.engine import CBOMScannerEngine, PathTraversalError
from qshield.scanner.rules import CERT_PRESETS, SNIPPET_PRESETS
from qshield.server.events import EventHub
from qshield.server.schemas import (
    BenchmarkSuiteRequest,
    BitcoinAuditUtxosRequest,
    BitcoinHybridMigrateRequest,
    BitcoinKeygenRequest,
    ComplianceAssessRequest,
    CreateKeyRequest,
    EnvelopeDecryptRequest,
    EnvelopeEncryptRequest,
    InspectCertRequest,
    IssueCertRequest,
    KeyActionRequest,
    RevokeCertRequest,
    ScanSnippetRequest,
    ScanWorkspaceRequest,
    SignMessageRequest,
    TlsHandshakeRequest,
    VerifyChainRequest,
    VerifyMessageRequest,
)


@dataclass
class QShieldContainer:
    """Service container attached to ``app.state.container``."""

    settings: QShieldSettings
    db: DatabaseManager
    core: NativePQCCore
    hub: EventHub
    kms: KMSService
    scanner: CBOMScannerEngine
    gateway: GatewayService
    pki: PKIService
    compliance: ComplianceEngine
    bitcoin: BitcoinQuantumService
    started_at: float
    http_requests_total: int = 0


def build_container(settings: QShieldSettings | None = None) -> QShieldContainer:
    """Construct and initialize all backend services (idempotent schema + seed)."""
    cfg = settings or QShieldSettings.from_env()
    db = DatabaseManager(cfg.db_url)
    db.init_schema()
    core = get_native_core(cfg.dll_path)
    hub = EventHub()
    kms = KMSService(db=db, core=core, event_publisher=hub.publish_sync)
    scanner = CBOMScannerEngine(
        db=db,
        workspace_root=cfg.workspace_root,
        fast_scan_fn=core.fast_scan_buffer if core.loaded else None,
        audit_callback=lambda act, rtype, rid, msg: kms.append_audit_event(act, rtype, rid, msg),
    )
    gateway = GatewayService(core=core, kms=kms)
    pki = PKIService(db=db, core=core, kms=kms)
    compliance = ComplianceEngine(core=core, kms=kms, pki=pki, scanner=scanner)
    bitcoin = BitcoinQuantumService(core=core)

    if cfg.auto_seed:
        kms.seed_defaults()
        pki.seed_default_chain()
        if not scanner.list_scans(limit=1):
            baseline = SNIPPET_PRESETS[0]
            scanner.scan_snippet(
                filename=baseline["filename"],
                language=baseline["language"],
                content=baseline["content"],
                persist=True,
            )

    return QShieldContainer(
        settings=cfg,
        db=db,
        core=core,
        hub=hub,
        kms=kms,
        scanner=scanner,
        gateway=gateway,
        pki=pki,
        compliance=compliance,
        bitcoin=bitcoin,
        started_at=time.monotonic(),
    )


def create_app(settings: QShieldSettings | None = None) -> FastAPI:
    """Create configured FastAPI ASGI application for QShield PQC Enterprise."""
    container = build_container(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        container.hub.bind_loop(asyncio.get_running_loop())
        yield
        container.db.close()

    app = FastAPI(
        title="量盾 QShield PQC Enterprise API",
        description="纯软件企业级抗量子密码安全与迁移平台 v2.0（7-Engine C++20 FIPS 203/204/205 + Bitcoin secp256k1/BIP-340/P2QRH + CBOM + KMS + PKI）",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _count_requests(request: Request, call_next: Any) -> Response:
        container.http_requests_total += 1
        return await call_next(request)

    # ------------------------------------------------------------------
    # 1. Health, Overview, Doctor, Compliance, Benchmarks & Metrics
    # ------------------------------------------------------------------
    @app.get("/api/v1/health", tags=["system"])
    def get_health() -> dict[str, Any]:
        info = container.core.core_info()
        return {
            "status": "ok",
            "product": __product__,
            "version": __version__,
            "native_core_ready": info["loaded"],
            "engines_ready": info["engines_ready"],
            "engines_total": info["engines_total"],
            "uptime_s": round(time.monotonic() - container.started_at, 2),
        }

    @app.get("/api/v1/overview/summary", tags=["overview"])
    def get_overview_summary() -> dict[str, Any]:
        keys = container.kms.list_keys()
        active_keys = sum(1 for k in keys if k["status"] == "ACTIVE")
        revoked_keys = len(keys) - active_keys

        certs_info = container.pki.list_certificates()
        active_certs = sum(1 for c in certs_info["items"] if c["status"] == "VALID")
        revoked_certs = certs_info["crl_count"]

        scans = container.scanner.list_scans(limit=25)
        latest_scan = container.scanner.get_scan(scans[0]["scan_id"]) if scans else None

        crit_cnt = latest_scan["summary"]["critical"] if latest_scan else 0
        high_cnt = latest_scan["summary"]["high"] if latest_scan else 0
        med_cnt = latest_scan["summary"]["medium"] if latest_scan else 0
        safe_cnt = latest_scan["summary"]["safe"] if latest_scan else 0
        # Also include active PQC keys & certs in safe asset tally for holistic distribution
        safe_with_pqc = safe_cnt + active_keys + active_certs

        crit_algos = sorted({f["algorithm"] for f in (latest_scan["findings"] if latest_scan else []) if f["severity"] == "CRITICAL"})
        high_algos = sorted({f["algorithm"] for f in (latest_scan["findings"] if latest_scan else []) if f["severity"] == "HIGH"})
        med_algos = sorted({f["algorithm"] for f in (latest_scan["findings"] if latest_scan else []) if f["severity"] == "MEDIUM"})
        safe_algos = sorted(
            {f["algorithm"] for f in (latest_scan["findings"] if latest_scan else []) if f["severity"] == "SAFE"}
            | {k["algorithm"] for k in keys if k["status"] == "ACTIVE"}
        )

        assessment = container.compliance.assess()
        audit_verify = container.kms.verify_audit_chain()
        core_info = container.core.core_info()
        kats = container.core.run_kat_self_tests()

        return {
            "product": __product__,
            "version": __version__,
            "pqc_readiness_score": assessment["readiness_score"],
            "readiness_grade": assessment["readiness_grade"],
            "managed_keys_total": len(keys),
            "managed_keys_active": active_keys,
            "managed_keys_revoked": revoked_keys,
            "vulnerable_findings_count": crit_cnt + high_cnt + med_cnt,
            "critical_findings_count": crit_cnt,
            "high_findings_count": high_cnt,
            "medium_findings_count": med_cnt,
            "safe_findings_count": safe_with_pqc,
            "total_scans": len(scans),
            "active_certs_count": active_certs,
            "revoked_certs_count": revoked_certs,
            "audit_chain": {
                "valid": audit_verify["valid"],
                "entries_count": audit_verify["entries_checked"],
                "head_hash": audit_verify["head_hash"],
                "checked_at": audit_verify["verified_at"],
            },
            "native_core": {
                "loaded": core_info["loaded"],
                "version": core_info["version"],
                "engines_ready": core_info["engines_ready"],
                "engines_total": core_info["engines_total"],
                "simd_isa": core_info["simd_isa"],
                "threads": core_info["threads"],
                "self_test_passed": all(t["passed"] for t in kats),
            },
            "algorithm_distribution": [
                {
                    "category": "高危量子易破 (RSA/SHA-1/MD5/3DES)",
                    "risk": "CRITICAL",
                    "count": crit_cnt,
                    "algorithms": crit_algos,
                },
                {
                    "category": "待迁移经典公钥 (ECDSA/Ed25519/ECDH)",
                    "risk": "HIGH",
                    "count": high_cnt,
                    "algorithms": high_algos,
                },
                {
                    "category": "建议升级对称/协议 (AES-128/TLS 1.2)",
                    "risk": "MEDIUM",
                    "count": med_cnt,
                    "algorithms": med_algos,
                },
                {
                    "category": "已抗量子合规 (ML-KEM/ML-DSA/SLH-DSA)",
                    "risk": "SAFE",
                    "count": safe_with_pqc,
                    "algorithms": safe_algos,
                },
            ],
            "compliance_progress": [
                {
                    "standard": fw["name"],
                    "score": fw["score"],
                    "status": fw["status"],
                    "deadline": str(fw["target_year"]),
                }
                for fw in assessment["frameworks"]
            ],
            "recent_events": container.kms.list_audit_events(limit=15),
        }

    @app.get("/api/v1/system/doctor", tags=["system"])
    def get_system_doctor() -> dict[str, Any]:
        core_info = container.core.core_info()
        kats = container.core.run_kat_self_tests()
        audit_verify = container.kms.verify_audit_chain()
        keys = container.kms.list_keys()
        scans = container.scanner.list_scans(limit=100)
        certs = container.pki.list_certificates()
        web_index = container.settings.web_dist_dir / "index.html"
        all_ok = core_info["loaded"] and all(t["passed"] for t in kats) and audit_verify["valid"]
        return {
            "status": "healthy" if all_ok else "degraded",
            "version": __version__,
            "native_core": core_info,
            "kat_self_tests": kats,
            "database": {
                "connected": True,
                "dialect": container.db.dialect,
                "keys_count": len(keys),
                "scans_count": len(scans),
                "certs_count": certs["total"],
                "audit_entries_count": audit_verify["entries_checked"],
            },
            "audit_chain": {
                "valid": audit_verify["valid"],
                "entries_count": audit_verify["entries_checked"],
                "head_hash": audit_verify["head_hash"],
            },
            "web_dist": {
                "available": web_index.exists(),
                "path": str(container.settings.web_dist_dir),
            },
        }

    @app.post("/api/v1/compliance/assess", tags=["compliance"])
    def post_compliance_assess(req: ComplianceAssessRequest) -> dict[str, Any]:
        return container.compliance.assess(
            data_shelf_life_years=req.data_shelf_life_years,
            migration_years=req.migration_years,
            crqc_horizon_years=req.crqc_horizon_years,
            scan_id=req.scan_id,
            org_sector=req.org_sector,
        )

    @app.post("/api/v1/benchmarks/pqc-suite", tags=["benchmarks"])
    def post_benchmarks_pqc_suite(req: BenchmarkSuiteRequest | None = None) -> dict[str, Any]:
        params = req or BenchmarkSuiteRequest()
        return container.core.run_benchmark_suite(
            iterations=params.iterations,
            include_slh_dsa=params.include_slh_dsa,
        )

    # ------------------------------------------------------------------
    # 2. CBOM Cryptography Asset Scanner & Exporters
    # ------------------------------------------------------------------
    @app.get("/api/v1/scanner/presets", tags=["scanner"])
    def get_scanner_presets() -> dict[str, Any]:
        return {"snippets": SNIPPET_PRESETS, "certs": CERT_PRESETS}

    @app.post("/api/v1/scanner/scan-snippet", tags=["scanner"])
    def post_scan_snippet(req: ScanSnippetRequest) -> dict[str, Any]:
        return container.scanner.scan_snippet(
            filename=req.filename,
            language=req.language,
            content=req.content,
            persist=req.persist,
        )

    @app.post("/api/v1/scanner/scan-workspace", tags=["scanner"])
    def post_scan_workspace(req: ScanWorkspaceRequest | None = None) -> dict[str, Any]:
        params = req or ScanWorkspaceRequest()
        try:
            return container.scanner.scan_workspace(
                target_subdir=params.target_subdir,
                max_files=params.max_files,
                persist=params.persist,
            )
        except PathTraversalError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/scanner/inspect-cert", tags=["scanner"])
    def post_inspect_cert(req: InspectCertRequest) -> dict[str, Any]:
        return container.scanner.inspect_cert(req.pem_text)

    @app.get("/api/v1/scanner/scans", tags=["scanner"])
    def get_scans(limit: int = Query(default=30, ge=1, le=200)) -> dict[str, Any]:
        items = container.scanner.list_scans(limit=limit)
        return {"items": items, "total": len(items)}

    @app.get("/api/v1/scanner/scans/{scan_id}", tags=["scanner"])
    def get_scan_detail(scan_id: str) -> dict[str, Any]:
        report = container.scanner.get_scan(scan_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"未找到扫描记录：{scan_id}")
        return report

    @app.get("/api/v1/scanner/scans/{scan_id}/export", tags=["scanner"])
    def export_scan(
        scan_id: str,
        fmt: str = Query(default="cyclonedx", alias="format"),
    ) -> Response:
        report = container.scanner.get_scan(scan_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"未找到扫描记录：{scan_id}")
        fmt_low = fmt.strip().lower()
        if fmt_low == "cyclonedx":
            cbom = container.scanner.export_cyclonedx(report)
            return Response(
                content=json.dumps(cbom, ensure_ascii=False, indent=2),
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{scan_id}_cbom_cyclonedx16.json"'},
            )
        if fmt_low == "csv":
            csv_text = container.scanner.export_csv(report)
            return Response(
                content=csv_text,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{scan_id}_cbom.csv"'},
            )
        if fmt_low in ("markdown", "md"):
            md_text = container.scanner.export_markdown(report)
            return Response(
                content=md_text,
                media_type="text/markdown; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{scan_id}_audit_report.md"'},
            )
        raise HTTPException(status_code=400, detail=f"不支持的导出格式：{fmt}（可选 cyclonedx|csv|markdown）")

    # ------------------------------------------------------------------
    # 3. PQC Key Management Service (KMS) & Hash-Chained Audit Ledger
    # ------------------------------------------------------------------
    @app.get("/api/v1/kms/keys", tags=["kms"])
    def get_kms_keys() -> dict[str, Any]:
        items = container.kms.list_keys()
        return {"items": items, "total": len(items)}

    @app.post("/api/v1/kms/keys", tags=["kms"])
    def post_kms_key(req: CreateKeyRequest) -> dict[str, Any]:
        try:
            return container.kms.create_key(
                alias=req.alias,
                algorithm=req.algorithm,
                purpose=req.purpose,
                description=req.description,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/kms/keys/{key_id}/rotate", tags=["kms"])
    def post_rotate_key(key_id: str, req: KeyActionRequest | None = None) -> dict[str, Any]:
        reason = req.reason if req else "定期策略轮换"
        try:
            return container.kms.rotate_key(key_id=key_id, reason=reason)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/kms/keys/{key_id}/revoke", tags=["kms"])
    def post_revoke_key(key_id: str, req: KeyActionRequest | None = None) -> dict[str, Any]:
        reason = req.reason if req else "主动安全吊销"
        try:
            return container.kms.revoke_key(key_id=key_id, reason=reason)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/v1/kms/audit", tags=["kms"])
    def get_kms_audit(limit: int = Query(default=50, ge=1, le=500)) -> dict[str, Any]:
        items = container.kms.list_audit_events(limit=limit)
        verify = container.kms.verify_audit_chain()
        return {"items": items, "total": verify["entries_checked"], "chain_valid": verify["valid"]}

    @app.get("/api/v1/kms/audit/verify", tags=["kms"])
    def get_kms_audit_verify() -> dict[str, Any]:
        return container.kms.verify_audit_chain()

    # ------------------------------------------------------------------
    # 4. Production Hybrid Encryption, Signature & TLS 1.3 Gateway
    # ------------------------------------------------------------------
    @app.post("/api/v1/gateway/envelope/encrypt", tags=["gateway"])
    def post_envelope_encrypt(req: EnvelopeEncryptRequest) -> dict[str, Any]:
        try:
            return container.gateway.envelope_encrypt(
                plaintext=req.plaintext,
                aad=req.aad,
                key_id=req.key_id,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/gateway/envelope/decrypt", tags=["gateway"])
    def post_envelope_decrypt(req: EnvelopeDecryptRequest) -> JSONResponse:
        try:
            ok, payload = container.gateway.envelope_decrypt(
                key_id=req.key_id,
                key_version=req.key_version,
                aad=req.aad,
                envelope=req.envelope.model_dump(),
                tamper_byte_index=req.tamper_byte_index,
                tamper_target=req.tamper_target,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return JSONResponse(status_code=200 if ok else 400, content=payload)

    @app.post("/api/v1/gateway/sign", tags=["gateway"])
    def post_gateway_sign(req: SignMessageRequest) -> dict[str, Any]:
        try:
            return container.gateway.sign_message(
                message=req.message,
                key_id=req.key_id,
                algorithm=req.algorithm,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/gateway/verify", tags=["gateway"])
    def post_gateway_verify(req: VerifyMessageRequest) -> dict[str, Any]:
        try:
            return container.gateway.verify_message(
                message=req.message,
                signature_b64=req.signature_b64,
                key_id=req.key_id,
                key_version=req.key_version,
                public_key_hex=req.public_key_hex,
                algorithm=req.algorithm,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/gateway/tls-handshake", tags=["gateway"])
    def post_tls_handshake(req: TlsHandshakeRequest | None = None) -> dict[str, Any]:
        params = req or TlsHandshakeRequest()
        return container.gateway.analyze_tls_handshake(
            iterations=params.iterations,
            mtu_bytes=params.mtu_bytes,
        )

    # ------------------------------------------------------------------
    # 5. 3-Tier PQC PKI Certificate Authority
    # ------------------------------------------------------------------
    @app.get("/api/v1/pki/certs", tags=["pki"])
    def get_pki_certs() -> dict[str, Any]:
        return container.pki.list_certificates()

    @app.post("/api/v1/pki/issue", tags=["pki"])
    def post_pki_issue(req: IssueCertRequest) -> dict[str, Any]:
        try:
            return container.pki.issue_certificate(
                common_name=req.common_name,
                organization=req.organization,
                sans=req.sans or [req.common_name],
                key_algorithm=req.key_algorithm,
                issuer_cert_id=req.issuer_cert_id,
                validity_days=req.validity_days,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/pki/verify-chain", tags=["pki"])
    def post_pki_verify_chain(req: VerifyChainRequest) -> dict[str, Any]:
        try:
            return container.pki.verify_chain(req.cert_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/pki/certs/{cert_id}/revoke", tags=["pki"])
    def post_pki_revoke(cert_id: str, req: RevokeCertRequest | None = None) -> dict[str, Any]:
        reason = req.reason if req else "KEY_COMPROMISE"
        try:
            return container.pki.revoke_certificate(cert_id=cert_id, reason=reason)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # 5B. Bitcoin secp256k1 / BIP-340 / BIP-360 P2QRH Post-Quantum Lab
    # ------------------------------------------------------------------
    @app.get("/api/v1/bitcoin/status", tags=["bitcoin"])
    def get_bitcoin_status() -> dict[str, Any]:
        return container.bitcoin.status()

    @app.post("/api/v1/bitcoin/keygen-addresses", tags=["bitcoin"])
    def post_bitcoin_keygen_addresses(req: BitcoinKeygenRequest | None = None) -> dict[str, Any]:
        params = req or BitcoinKeygenRequest()
        try:
            return container.bitcoin.keygen_addresses(
                private_key_hex=params.private_key_hex,
                pqc_alg=params.pqc_alg,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/bitcoin/audit-utxos", tags=["bitcoin"])
    def post_bitcoin_audit_utxos(req: BitcoinAuditUtxosRequest | None = None) -> dict[str, Any]:
        params = req or BitcoinAuditUtxosRequest()
        try:
            return container.bitcoin.audit_utxos(
                utxos=params.utxos,
                qpu_shor_time_sec=params.qpu_shor_time_sec,
                mempool_congestion_multiplier=params.mempool_congestion_multiplier,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/bitcoin/hybrid-migrate", tags=["bitcoin"])
    def post_bitcoin_hybrid_migrate(req: BitcoinHybridMigrateRequest) -> dict[str, Any]:
        """Execute BIP-340 Schnorr + FIPS 204/205 PQC hybrid witness signing & verification.

        NOTE: When ``tamper_mode != 'none'``, returns HTTP 200 with
        ``overall_verified=False, tamper_intercepted=True, error_code=...`` so the
        console displays deterministic tamper-interception telemetry cleanly.
        """
        try:
            res = container.bitcoin.hybrid_migrate(
                utxo_txid=req.utxo_txid,
                vout=req.vout,
                amount_btc=req.amount_btc,
                destination_type=req.destination_type,
                tamper_mode=req.tamper_mode,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        act = "BITCOIN_P2QRH_MIGRATED" if res["overall_verified"] else "BITCOIN_TAMPER_INTERCEPTED"
        container.kms.append_audit_event(
            act,
            "bitcoin_utxo",
            res["migration_id"],
            f"{req.destination_type} ({req.amount_btc} BTC, mode={req.tamper_mode}): {res['message_zh']}",
        )
        return res

    # ------------------------------------------------------------------
    # 6. WebSocket Audit Stream, Prometheus /metrics & Static SPA
    # ------------------------------------------------------------------
    @app.websocket("/ws/events")
    async def ws_events(websocket: WebSocket) -> None:
        recent = container.kms.list_audit_events(limit=15)
        await container.hub.connect(websocket, recent)
        try:
            while True:
                msg = await websocket.receive_text()
                if msg.strip().lower() == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
        except WebSocketDisconnect:
            container.hub.disconnect(websocket)
        except Exception:
            container.hub.disconnect(websocket)

    @app.get("/metrics", response_class=PlainTextResponse, tags=["observability"])
    def get_metrics() -> str:
        keys = container.kms.list_keys()
        scans = container.scanner.list_scans(limit=100)
        certs = container.pki.list_certificates()
        audit = container.kms.verify_audit_chain()
        core_info = container.core.core_info()
        lines = [
            "# HELP qshield_keys_total Total managed PQC keys in KMS",
            "# TYPE qshield_keys_total gauge",
            f"qshield_keys_total {len(keys)}",
            "# HELP qshield_scans_total Total persisted CBOM scans",
            "# TYPE qshield_scans_total gauge",
            f"qshield_scans_total {len(scans)}",
            "# HELP qshield_certs_total Total issued PQC PKI certificates",
            "# TYPE qshield_certs_total gauge",
            f"qshield_certs_total {certs['total']}",
            "# HELP qshield_audit_chain_valid Whether SHA-256 audit hash chain is intact (1=valid)",
            "# TYPE qshield_audit_chain_valid gauge",
            f"qshield_audit_chain_valid {1 if audit['valid'] else 0}",
            "# HELP qshield_native_engines_ready Number of active C++20 PQC engines",
            "# TYPE qshield_native_engines_ready gauge",
            f"qshield_native_engines_ready {core_info['engines_ready']}",
            "# HELP qshield_http_requests_total Total HTTP requests handled",
            "# TYPE qshield_http_requests_total counter",
            f"qshield_http_requests_total {container.http_requests_total}",
        ]
        return "\n".join(lines) + "\n"

    # Static SPA mount when web_dist exists
    web_dist: Path = container.settings.web_dist_dir
    assets_dir = web_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/", include_in_schema=False)
    def serve_spa_root() -> Response:
        index_file = web_dist / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return JSONResponse(
            {
                "product": __product__,
                "version": __version__,
                "message": "量盾 QShield PQC 后端 API 已就绪，请访问 /docs 或构建 frontend -> web_dist/",
            }
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa_fallback(full_path: str) -> Response:
        if full_path.startswith(("api/", "ws/", "docs", "openapi.json", "redoc", "metrics")):
            raise HTTPException(status_code=404, detail="接口路径不存在")
        candidate = (web_dist / full_path).resolve()
        try:
            candidate.relative_to(web_dist.resolve())
            if candidate.is_file():
                return FileResponse(str(candidate))
        except ValueError:
            pass
        index_file = web_dist / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        raise HTTPException(status_code=404, detail="未找到前端静态资源")

    return app
