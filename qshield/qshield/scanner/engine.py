"""CBOM Cryptographic Asset Scanner Engine with CycloneDX 1.6 / CSV / Markdown export."""

from __future__ import annotations

import csv
import io
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import desc, select

from qshield import __product__, __version__
from qshield.db.models import ScanRecord
from qshield.db.session import DatabaseManager
from qshield.scanner.cert_inspector import inspect_pem_certificate
from qshield.scanner.rules import CRYPTO_RULES

SCANNABLE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".go",
        ".java",
        ".js",
        ".ts",
        ".tsx",
        ".jsx",
        ".c",
        ".cc",
        ".cpp",
        ".h",
        ".hpp",
        ".conf",
        ".cnf",
        ".cfg",
        ".ini",
        ".yaml",
        ".yml",
        ".toml",
        ".json",
        ".txt",
        ".pem",
        ".pub",
        ".sh",
        ".ps1",
        ".env",
        ".nginx",
    }
)

EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        "web_dist",
        "dist",
        "build",
        "data",
    }
)

MAX_FILE_BYTES = 512 * 1024


class PathTraversalError(ValueError):
    """Raised when a requested workspace path attempts to escape the allowed root."""


class CBOMScannerEngine:
    """Scans code snippets and real workspace files for quantum-vulnerable cryptography."""

    def __init__(
        self,
        db: DatabaseManager,
        workspace_root: Path,
        fast_scan_fn: Callable[[bytes], int] | None = None,
        audit_callback: Callable[[str, str, str, str], None] | None = None,
    ) -> None:
        self.db = db
        self.workspace_root = workspace_root.resolve()
        self._fast_scan_fn = fast_scan_fn
        self._audit_callback = audit_callback

    def _scan_text(self, file_path: str, content: str) -> tuple[list[dict[str, Any]], int]:
        """Run all compiled rules over text lines and return findings plus line count."""
        lines = content.splitlines()
        findings: list[dict[str, Any]] = []

        # Optional C++20 SIMD/OpenMP fast pre-scan trigger for large buffers
        if self._fast_scan_fn is not None and len(content) >= 4096:
            try:
                _ = self._fast_scan_fn(content.encode("utf-8", errors="ignore"))
            except Exception:
                pass

        for line_idx, raw_line in enumerate(lines, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            seen_rule_ids: set[str] = set()
            for rule in CRYPTO_RULES:
                match = rule.pattern.search(raw_line)
                if match is None or rule.rule_id in seen_rule_ids:
                    continue
                seen_rule_ids.add(rule.rule_id)
                findings.append(
                    {
                        "id": f"fnd_{uuid.uuid4().hex[:10]}",
                        "rule_id": rule.rule_id,
                        "file_path": file_path,
                        "line": line_idx,
                        "column": match.start() + 1,
                        "algorithm": rule.algorithm,
                        "category": rule.category,
                        "severity": rule.severity,
                        "quantum_threat": rule.quantum_threat,
                        "rationale_zh": rule.rationale_zh,
                        "recommended_algorithm": rule.recommended_algorithm,
                        "matched_line": stripped[:240],
                        "patch_before": stripped[:240],
                        "patch_after": rule.patch_template_after,
                        "cwe": rule.cwe,
                    }
                )
        return findings, len(lines)

    @staticmethod
    def _compute_summary_and_hndl(findings: list[dict[str, Any]]) -> tuple[dict[str, int], float]:
        counts = {"total": len(findings), "critical": 0, "high": 0, "medium": 0, "safe": 0}
        for item in findings:
            sev = str(item.get("severity", "MEDIUM")).upper()
            if sev == "CRITICAL":
                counts["critical"] += 1
            elif sev == "HIGH":
                counts["high"] += 1
            elif sev == "MEDIUM":
                counts["medium"] += 1
            elif sev == "SAFE":
                counts["safe"] += 1

        # Weighted HNDL risk score (0..100): higher when critical/high findings dominate
        weighted_risk = counts["critical"] * 22.0 + counts["high"] * 12.0 + counts["medium"] * 5.0
        mitigation_credit = min(20.0, counts["safe"] * 3.0)
        if counts["critical"] + counts["high"] + counts["medium"] == 0:
            hndl_score = 5.0 if counts["safe"] > 0 else 0.0
        else:
            raw = 100.0 * (1.0 - (1.0 / (1.0 + weighted_risk / 45.0))) - mitigation_credit * 0.25
            hndl_score = max(10.0, min(99.0, raw))
        return counts, round(hndl_score, 1)

    def _persist_report(
        self,
        source_type: str,
        target: str,
        files_scanned: int,
        lines_scanned: int,
        elapsed_ms: float,
        findings: list[dict[str, Any]],
        persist: bool,
    ) -> dict[str, Any]:
        summary, hndl_score = self._compute_summary_and_hndl(findings)
        scan_id = f"scan_{uuid.uuid4().hex[:12]}"
        created_at = datetime.now(timezone.utc)

        if persist:
            with self.db.session() as sess:
                rec = ScanRecord(
                    scan_id=scan_id,
                    source_type=source_type,
                    target=target,
                    files_scanned=files_scanned,
                    lines_scanned=lines_scanned,
                    elapsed_ms=round(elapsed_ms, 2),
                    hndl_risk_score=hndl_score,
                    critical_count=summary["critical"],
                    high_count=summary["high"],
                    medium_count=summary["medium"],
                    safe_count=summary["safe"],
                    findings_json=json.dumps(findings, ensure_ascii=False),
                    created_at=created_at,
                )
                sess.add(rec)
            if self._audit_callback is not None:
                self._audit_callback(
                    "CBOM_SCAN",
                    "scan",
                    scan_id,
                    f"完成 CBOM 资产扫描（目标：{target}，文件 {files_scanned} 个，高危 {summary['critical']} 项，待迁移 {summary['high']} 项，HNDL 风险 {hndl_score}）",
                )

        return {
            "scan_id": scan_id,
            "source_type": source_type,
            "target": target,
            "created_at": created_at.isoformat(),
            "files_scanned": files_scanned,
            "lines_scanned": lines_scanned,
            "elapsed_ms": round(elapsed_ms, 2),
            "hndl_risk_score": hndl_score,
            "summary": summary,
            "findings": findings,
        }

    def scan_snippet(
        self,
        filename: str,
        content: str,
        language: str | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Scan an uploaded/pasted source code or configuration snippet."""
        t0 = time.perf_counter()
        safe_name = (filename or "snippet.conf").strip().replace("\\", "/")
        if language:
            safe_name = f"{safe_name}"
        findings, line_count = self._scan_text(safe_name, content or "")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return self._persist_report(
            source_type="snippet",
            target=safe_name,
            files_scanned=1,
            lines_scanned=line_count,
            elapsed_ms=elapsed_ms,
            findings=findings,
            persist=persist,
        )

    def _resolve_safe_subdir(self, target_subdir: str) -> Path:
        """Resolve a subdirectory strictly inside workspace_root; block any traversal."""
        raw = (target_subdir or "").strip()
        if not raw or raw in (".", "./"):
            return self.workspace_root

        # Block absolute paths, drive letters, null bytes, and explicit '..' segments
        if "\x00" in raw or raw.startswith(("/", "\\")) or ":" in raw:
            raise PathTraversalError("禁止越权路径访问：仅允许扫描工作区内的相对子目录")
        parts = Path(raw).parts
        if any(part == ".." for part in parts):
            raise PathTraversalError("禁止路径穿越（..）：仅允许扫描工作区内的受控目录")

        candidate = (self.workspace_root / raw).resolve()
        try:
            candidate.relative_to(self.workspace_root)
        except ValueError as exc:
            raise PathTraversalError("目标路径超出允许的安全工作区边界") from exc

        if not candidate.exists():
            raise FileNotFoundError(f"目标路径不存在：{raw}")
        return candidate

    def scan_workspace(
        self,
        target_subdir: str = "",
        max_files: int = 120,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Scan real files inside the permitted workspace root."""
        t0 = time.perf_counter()
        bounded_max = max(1, min(int(max_files), 500))
        target_path = self._resolve_safe_subdir(target_subdir)

        files_to_scan: list[Path] = []
        if target_path.is_file():
            files_to_scan.append(target_path)
        else:
            for item in sorted(target_path.rglob("*")):
                if len(files_to_scan) >= bounded_max:
                    break
                if item.is_symlink():
                    try:
                        item.resolve().relative_to(self.workspace_root)
                    except ValueError:
                        continue
                if not item.is_file():
                    continue
                if any(part in EXCLUDED_DIRS for part in item.parts):
                    continue
                if item.suffix.lower() not in SCANNABLE_EXTENSIONS:
                    continue
                try:
                    if item.stat().st_size > MAX_FILE_BYTES:
                        continue
                except OSError:
                    continue
                files_to_scan.append(item)

        all_findings: list[dict[str, Any]] = []
        total_lines = 0
        for fpath in files_to_scan:
            try:
                text = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = fpath.relative_to(self.workspace_root).as_posix()
            f_findings, f_lines = self._scan_text(rel, text)
            all_findings.extend(f_findings)
            total_lines += f_lines

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        target_label = target_subdir.strip() or self.workspace_root.name
        return self._persist_report(
            source_type="workspace",
            target=target_label,
            files_scanned=len(files_to_scan),
            lines_scanned=total_lines,
            elapsed_ms=elapsed_ms,
            findings=all_findings,
            persist=persist,
        )

    def scan_arbitrary_path_cli(self, target_path: Path, max_files: int = 250) -> dict[str, Any]:
        """Local CLI scan helper allowing scanning a user-specified local file or directory."""
        t0 = time.perf_counter()
        resolved = target_path.resolve()
        if not resolved.exists():
            raise FileNotFoundError(f"扫描路径不存在：{resolved}")
        files: list[Path] = []
        if resolved.is_file():
            files.append(resolved)
        else:
            for item in sorted(resolved.rglob("*")):
                if len(files) >= max_files:
                    break
                if not item.is_file() or any(p in EXCLUDED_DIRS for p in item.parts):
                    continue
                if item.suffix.lower() not in SCANNABLE_EXTENSIONS:
                    continue
                files.append(item)

        all_findings: list[dict[str, Any]] = []
        total_lines = 0
        for fpath in files:
            try:
                text = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = fpath.name if resolved.is_file() else fpath.relative_to(resolved).as_posix()
            f_findings, f_lines = self._scan_text(rel, text)
            all_findings.extend(f_findings)
            total_lines += f_lines

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return self._persist_report(
            source_type="cli_path",
            target=str(resolved),
            files_scanned=len(files),
            lines_scanned=total_lines,
            elapsed_ms=elapsed_ms,
            findings=all_findings,
            persist=False,
        )

    def inspect_cert(self, pem_text: str) -> dict[str, Any]:
        """Inspect PEM X.509 / SSH / QShield PQC certificate text."""
        result = inspect_pem_certificate(pem_text)
        if result.get("valid_pem") and self._audit_callback is not None:
            self._audit_callback(
                "CERT_INSPECT",
                "certificate",
                str(result.get("serial_number", "unknown")),
                f"解析证书 {result.get('subject')}（算法：{result.get('public_key_algorithm')}，量子风险：{result.get('quantum_risk')}）",
            )
        return result

    def list_scans(self, limit: int = 30) -> list[dict[str, Any]]:
        """List persisted CBOM scans ordered newest first."""
        with self.db.session() as sess:
            rows = sess.scalars(select(ScanRecord).order_by(desc(ScanRecord.created_at)).limit(limit)).all()
            return [
                {
                    "scan_id": row.scan_id,
                    "source_type": row.source_type,
                    "target": row.target,
                    "created_at": row.created_at.isoformat(),
                    "files_scanned": row.files_scanned,
                    "lines_scanned": row.lines_scanned,
                    "elapsed_ms": row.elapsed_ms,
                    "hndl_risk_score": row.hndl_risk_score,
                    "summary": {
                        "total": row.critical_count + row.high_count + row.medium_count + row.safe_count,
                        "critical": row.critical_count,
                        "high": row.high_count,
                        "medium": row.medium_count,
                        "safe": row.safe_count,
                    },
                }
                for row in rows
            ]

    def get_scan(self, scan_id: str) -> dict[str, Any] | None:
        """Retrieve a full scan report by scan_id."""
        with self.db.session() as sess:
            row = sess.get(ScanRecord, scan_id)
            if row is None:
                return None
            return {
                "scan_id": row.scan_id,
                "source_type": row.source_type,
                "target": row.target,
                "created_at": row.created_at.isoformat(),
                "files_scanned": row.files_scanned,
                "lines_scanned": row.lines_scanned,
                "elapsed_ms": row.elapsed_ms,
                "hndl_risk_score": row.hndl_risk_score,
                "summary": {
                    "total": row.critical_count + row.high_count + row.medium_count + row.safe_count,
                    "critical": row.critical_count,
                    "high": row.high_count,
                    "medium": row.medium_count,
                    "safe": row.safe_count,
                },
                "findings": json.loads(row.findings_json),
            }

    @staticmethod
    def export_cyclonedx(report: dict[str, Any]) -> dict[str, Any]:
        """Export scan report in CycloneDX 1.6 CBOM JSON format."""
        components: list[dict[str, Any]] = []
        vulnerabilities: list[dict[str, Any]] = []

        for idx, finding in enumerate(report.get("findings", []), start=1):
            bom_ref = f"crypto-asset-{idx}-{finding.get('id', idx)}"
            sev = str(finding.get("severity", "MEDIUM")).upper()
            components.append(
                {
                    "type": "cryptographic-asset",
                    "bom-ref": bom_ref,
                    "name": finding.get("algorithm", "Unknown"),
                    "description": finding.get("rationale_zh", ""),
                    "evidence": {
                        "occurrences": [
                            {
                                "location": f"{finding.get('file_path', '')}:{finding.get('line', 1)}",
                                "line": finding.get("line", 1),
                                "additionalContext": finding.get("matched_line", ""),
                            }
                        ]
                    },
                    "cryptoProperties": {
                        "assetType": "algorithm",
                        "algorithmProperties": {
                            "primitive": str(finding.get("category", "unknown")).lower(),
                            "nistQuantumSecurityLevel": 3 if sev == "SAFE" else 0,
                        },
                    },
                    "properties": [
                        {"name": "qshield:severity", "value": sev},
                        {"name": "qshield:quantumThreat", "value": str(finding.get("quantum_threat", ""))},
                        {"name": "qshield:recommendedReplacement", "value": str(finding.get("recommended_algorithm", ""))},
                    ],
                }
            )
            if sev in ("CRITICAL", "HIGH", "MEDIUM"):
                vulnerabilities.append(
                    {
                        "id": f"QSHIELD-HNDL-{finding.get('rule_id', idx)}",
                        "source": {"name": __product__},
                        "ratings": [{"severity": sev.lower(), "method": "other"}],
                        "description": finding.get("rationale_zh", ""),
                        "recommendation": f"迁移替换为 {finding.get('recommended_algorithm', 'NIST PQC 算法')}",
                        "affects": [{"ref": bom_ref}],
                    }
                )

        return {
            "bomFormat": "CycloneDX",
            "specVersion": "1.6",
            "serialNumber": f"urn:uuid:{uuid.uuid4()}",
            "version": 1,
            "metadata": {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "tools": {
                    "components": [
                        {
                            "type": "application",
                            "name": __product__,
                            "version": __version__,
                        }
                    ]
                },
                "component": {
                    "type": "application",
                    "name": report.get("target", "workspace"),
                },
                "properties": [
                    {"name": "qshield:scanId", "value": str(report.get("scan_id", ""))},
                    {"name": "qshield:hndlRiskScore", "value": str(report.get("hndl_risk_score", 0.0))},
                ],
            },
            "components": components,
            "vulnerabilities": vulnerabilities,
        }

    @staticmethod
    def export_csv(report: dict[str, Any]) -> str:
        """Export scan findings in strict RFC-4180 CSV format."""
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(
            [
                "scan_id",
                "file_path",
                "line",
                "algorithm",
                "category",
                "severity",
                "cwe",
                "quantum_threat",
                "recommended_algorithm",
                "matched_line",
            ]
        )
        scan_id = report.get("scan_id", "")
        for fnd in report.get("findings", []):
            writer.writerow(
                [
                    scan_id,
                    fnd.get("file_path", ""),
                    fnd.get("line", 1),
                    fnd.get("algorithm", ""),
                    fnd.get("category", ""),
                    fnd.get("severity", ""),
                    fnd.get("cwe", ""),
                    fnd.get("quantum_threat", ""),
                    fnd.get("recommended_algorithm", ""),
                    fnd.get("matched_line", ""),
                ]
            )
        return buf.getvalue()

    @staticmethod
    def export_markdown(report: dict[str, Any]) -> str:
        """Export scan report as a structured Chinese PQC migration audit Markdown report."""
        summary = report.get("summary", {})
        lines = [
            f"# 量盾 QShield PQC 密码资产（CBOM）迁移审计报告",
            "",
            f"- **扫描编号**：`{report.get('scan_id', '-')}`",
            f"- **扫描目标**：`{report.get('target', '-')}`（类型：`{report.get('source_type', '-')}`）",
            f"- **生成时间**：`{report.get('created_at', '-')}`",
            f"- **覆盖范围**：`{report.get('files_scanned', 0)}` 个文件 / `{report.get('lines_scanned', 0)}` 行代码（耗时 `{report.get('elapsed_ms', 0)} ms`）",
            f"- **HNDL 综合风险评分**：**`{report.get('hndl_risk_score', 0)} / 100`**",
            "",
            "## 风险分布汇总",
            "",
            "| 严重等级 | 发现数量 | 处置优先级 |",
            "| :--- | ---: | :--- |",
            f"| CRITICAL（极高危） | {summary.get('critical', 0)} | P0 — 立即阻断并迁移替换 |",
            f"| HIGH（高危待迁移） | {summary.get('high', 0)} | P1 — 纳入 2027-2030 PQC 切换计划 |",
            f"| MEDIUM（中危建议升级） | {summary.get('medium', 0)} | P2 — 升级至 AES-256-GCM / TLS 1.3 |",
            f"| SAFE（已抗量子合规） | {summary.get('safe', 0)} | 合规基线保持 |",
            "",
            "## 密码资产发现明细与迁移补丁",
            "",
        ]
        for idx, fnd in enumerate(report.get("findings", []), start=1):
            lines.extend(
                [
                    f"### {idx}. [{fnd.get('severity')}] {fnd.get('algorithm')} — `{fnd.get('file_path')}:{fnd.get('line')}`",
                    f"- **量子威胁**：{fnd.get('quantum_threat')}",
                    f"- **风险说明**：{fnd.get('rationale_zh')}",
                    f"- **推荐替换**：`{fnd.get('recommended_algorithm')}`（{fnd.get('cwe')}）",
                    "```diff",
                    f"- {fnd.get('patch_before', '')}",
                    f"+ {fnd.get('patch_after', '')}",
                    "```",
                    "",
                ]
            )
        return "\n".join(lines)
