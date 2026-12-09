"""Enterprise PQC Compliance Assessment (NIST IR 8547 / CNSA 2.0 / GM-PQC) & Mosca HNDL Engine."""

from __future__ import annotations

from typing import Any

from qshield.core.native_bridge import NativePQCCore
from qshield.kms.service import KMSService
from qshield.pki.service import PKIService
from qshield.scanner.engine import CBOMScannerEngine


class ComplianceEngine:
    """Evaluates enterprise PQC readiness, Mosca X+Y>Z urgency, and prioritized remediation."""

    def __init__(
        self,
        core: NativePQCCore,
        kms: KMSService,
        pki: PKIService,
        scanner: CBOMScannerEngine,
    ) -> None:
        self.core = core
        self.kms = kms
        self.pki = pki
        self.scanner = scanner

    def assess(
        self,
        data_shelf_life_years: float = 10.0,
        migration_years: float = 3.0,
        crqc_horizon_years: float = 10.0,
        scan_id: str | None = None,
        org_sector: str = "金融与关键信息基础设施",
    ) -> dict[str, Any]:
        """Compute readiness score, Mosca HNDL model, compliance standards, and roadmap."""
        x_val = max(0.5, min(float(data_shelf_life_years), 50.0))
        y_val = max(0.5, min(float(migration_years), 20.0))
        z_val = max(2.0, min(float(crqc_horizon_years), 30.0))
        x_plus_y = round(x_val + y_val, 2)
        margin = round(z_val - x_plus_y, 2)
        hndl_at_risk = x_plus_y > z_val

        if margin <= -4.0:
            urgency_level = "CRITICAL"
            urgency_score = min(100.0, round(85.0 + abs(margin) * 2.0, 1))
            summary_zh = (
                f"极高 HNDL 暴露风险：数据保密期 X({x_val:.1f}年) + 迁移周期 Y({y_val:.1f}年) = {x_plus_y:.1f}年，"
                f"已超出 CRQC 预计到来窗口 Z({z_val:.1f}年) {abs(margin):.1f} 年。面向「{org_sector}」须立即启动混合加密拦截。"
            )
        elif margin < 0.0:
            urgency_level = "HIGH"
            urgency_score = round(68.0 + abs(margin) * 4.0, 1)
            summary_zh = (
                f"高危 HNDL 风险：X+Y({x_plus_y:.1f}年) > Z({z_val:.1f}年)，超出安全裕度 {abs(margin):.1f} 年，"
                "需在 12 个月内完成核心 TLS 1.3 X25519+ML-KEM-768 混合升级。"
            )
        elif margin <= 2.5:
            urgency_level = "MODERATE"
            urgency_score = round(42.0 + (2.5 - margin) * 9.0, 1)
            summary_zh = (
                f"中等紧迫度：安全裕度仅剩 {margin:.1f} 年，建议立即开展全量 CBOM 盘点并灰度部署 PQC PKI 证书链。"
            )
        else:
            urgency_level = "CONTROLLED"
            urgency_score = max(12.0, round(32.0 - margin * 2.5, 1))
            summary_zh = (
                f"窗口可控：当前安全裕度 {margin:.1f} 年，可按 NIST IR 8547 路线图分批平滑完成抗量子迁移。"
            )

        # Gather live telemetry from KMS, PKI, and Scanner
        keys = self.kms.list_keys()
        active_keys = [k for k in keys if k["status"] == "ACTIVE"]
        certs_info = self.pki.list_certificates()
        active_certs = [c for c in certs_info["items"] if c["status"] == "VALID"]
        audit_verify = self.kms.verify_audit_chain()

        scan_report = self.scanner.get_scan(scan_id) if scan_id else None
        if scan_report is None:
            recent_scans = self.scanner.list_scans(limit=1)
            if recent_scans:
                scan_report = self.scanner.get_scan(recent_scans[0]["scan_id"])

        crit_cnt = scan_report["summary"]["critical"] if scan_report else 0
        high_cnt = scan_report["summary"]["high"] if scan_report else 0
        safe_cnt = scan_report["summary"]["safe"] if scan_report else 0

        # Compute readiness score (0..100) from real platform posture
        base_score = 45.0
        if any(k["algorithm"] == "HYBRID-X25519-ML-KEM-768" for k in active_keys):
            base_score += 15.0
        if any(k["algorithm"].startswith("ML-DSA") for k in active_keys):
            base_score += 12.0
        if any(k["algorithm"].startswith("SLH-DSA") for k in active_keys):
            base_score += 8.0
        if len(active_certs) >= 3:
            base_score += 10.0
        if audit_verify["valid"]:
            base_score += 5.0
        if self.core.loaded:
            base_score += 5.0

        # Deduct for unmitigated CBOM vulnerabilities
        penalty = min(40.0, crit_cnt * 6.0 + high_cnt * 3.0)
        bonus = min(10.0, safe_cnt * 2.0)
        readiness_score = round(max(15.0, min(98.0, base_score - penalty + bonus)), 1)

        if readiness_score >= 85.0:
            grade = "A"
        elif readiness_score >= 70.0:
            grade = "B"
        elif readiness_score >= 55.0:
            grade = "C"
        else:
            grade = "D"

        nist_score = round(min(100.0, readiness_score + 2.0), 1)
        cnsa_score = round(max(10.0, readiness_score - 4.0), 1)
        gm_score = round(min(100.0, readiness_score - 1.5), 1)

        def _status(score: float) -> str:
            if score >= 82.0:
                return "达标"
            if score >= 62.0:
                return "推进中"
            return "待整改"

        frameworks = [
            {
                "id": "nist_ir_8547",
                "name": "NIST IR 8547 (FIPS 203/204/205)",
                "score": nist_score,
                "status": _status(nist_score),
                "controls_passed": int(round(nist_score / 10.0)),
                "controls_total": 10,
                "target_year": 2030,
                "notes_zh": "2030 年后弃用 112-bit 经典公钥（RSA-2048），2035 年全面禁止非抗量子公钥算法。",
            },
            {
                "id": "cnsa_2_0",
                "name": "CNSA 2.0 国家安全算法套件",
                "score": cnsa_score,
                "status": _status(cnsa_score),
                "controls_passed": int(round(cnsa_score / 12.5)),
                "controls_total": 8,
                "target_year": 2027,
                "notes_zh": "要求软件/固件签名优先采用 ML-DSA-87 / SLH-DSA，对称加密全面升级至 AES-256-GCM。",
            },
            {
                "id": "gm_pqc",
                "name": "商密抗量子迁移标准 (GM-PQC)",
                "score": gm_score,
                "status": _status(gm_score),
                "controls_passed": int(round(gm_score / 12.5)),
                "controls_total": 8,
                "target_year": 2028,
                "notes_zh": "金融、政务与关键基础设施优先部署混合抗量子 TLS 网关与全生命周期 KMS 审计链。",
            },
        ]

        roadmap = [
            {
                "phase": "阶段一（0-3 个月）",
                "priority": "P0",
                "title": "清零高危遗留密码与全量 CBOM 建账",
                "action": "在边缘网关禁用 TLS 1.0/1.1、SHA-1、MD5 与 RSA-1024，接入自动化 CycloneDX 1.6 CBOM 门禁。",
                "impact_score": 30,
            },
            {
                "phase": "阶段二（3-9 个月）",
                "priority": "P1",
                "title": "核心链路启用 X25519+ML-KEM-768 混合加密",
                "action": "在对外 TLS 1.3 入口与核心数据信封网关开启混合密钥封装 + AES-256-GCM，消除 HNDL 窃听归档威胁。",
                "impact_score": 35,
            },
            {
                "phase": "阶段三（9-18 个月）",
                "priority": "P1",
                "title": "切换三级 PQC PKI 证书链与制品签章",
                "action": "以 SLH-DSA 根 CA + ML-DSA-65 中间/叶子证书替代传统 RSA/ECDSA 证书链，并落实定期 KMS 自动轮换。",
                "impact_score": 25,
            },
            {
                "phase": "阶段四（18-24 个月）",
                "priority": "P2",
                "title": "全站密码敏捷治理与合规持续审计",
                "action": "将 SHA-256 哈希链审计日志对接 SIEM，持续验证 NIST IR 8547 / CNSA 2.0 指标并完成外部合规认证。",
                "impact_score": 10,
            },
        ]

        return {
            "readiness_score": readiness_score,
            "readiness_grade": grade,
            "mosca": {
                "x_shelf_life_years": x_val,
                "y_migration_years": y_val,
                "z_crqc_horizon_years": z_val,
                "x_plus_y": x_plus_y,
                "margin_years": margin,
                "hndl_at_risk": hndl_at_risk,
                "urgency_level": urgency_level,
                "urgency_score": urgency_score,
                "summary_zh": summary_zh,
            },
            "frameworks": frameworks,
            "threat_matrix": self.core.estimate_threat_matrix(
                data_shelf_life_years=x_val,
                migration_years=y_val,
                crqc_horizon_years=z_val,
            ),
            "roadmap": roadmap,
        }
