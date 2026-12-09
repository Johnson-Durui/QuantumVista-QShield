import React from "react";
import { ChevronDown, ChevronRight, Download } from "lucide-react";
import { qshieldApi, triggerFileDownload } from "../api/client";
import { DiffCodeBlock } from "../components/DiffCodeBlock";
import { riskLabelZh, riskPillClass } from "../components/VisualCharts";
import type { ScanFinding, ScanReport } from "../types/qshield";

interface ScannerFindingsTableProps {
  report: ScanReport;
  severityFilter: string;
  expandedIds: Record<string, boolean>;
  onChangeFilter: (f: string) => void;
  onToggleFinding: (f: ScanFinding) => void;
}

export const ScannerFindingsTable: React.FC<ScannerFindingsTableProps> = ({
  report,
  severityFilter,
  expandedIds,
  onChangeFilter,
  onToggleFinding,
}) => {
  const findings = Array.isArray(report.findings) ? report.findings : [];
  const summary = report.summary ?? {
    total: findings.length,
    critical: 0,
    high: 0,
    medium: 0,
    safe: 0,
  };
  const filteredFindings =
    severityFilter === "ALL"
      ? findings
      : findings.filter(
          (f) => (f.severity || "").toUpperCase() === severityFilter
        );

  return (
    <section className="qs-card">
      <div className="qs-card-head">
        <div className="qs-col" style={{ gap: 2 }}>
          <span className="qs-card-title">
            CBOM 审计结果 · <span className="qs-mono">{report.target}</span>
          </span>
          <span className="qs-card-subtitle qs-mono">
            扫描 ID {report.scan_id} | 文件 {report.files_scanned} | 代码行{" "}
            {report.lines_scanned} | 耗时 {report.elapsed_ms.toFixed(1)} ms |
            HNDL 风险指数 {report.hndl_risk_score}
          </span>
        </div>

        <div className="qs-row">
          <button
            type="button"
            className="qs-btn sm"
            onClick={() =>
              triggerFileDownload(
                qshieldApi.exportScanUrl(report.scan_id, "cyclonedx"),
                `${report.scan_id}-cbom-cyclonedx-1.6.json`
              )
            }
          >
            <Download size={12} />
            CycloneDX 1.6 JSON
          </button>
          <button
            type="button"
            className="qs-btn sm"
            onClick={() =>
              triggerFileDownload(
                qshieldApi.exportScanUrl(report.scan_id, "csv"),
                `${report.scan_id}-cbom.csv`
              )
            }
          >
            <Download size={12} />
            导出 CSV
          </button>
          <button
            type="button"
            className="qs-btn sm"
            onClick={() =>
              triggerFileDownload(
                qshieldApi.exportScanUrl(report.scan_id, "markdown"),
                `${report.scan_id}-migration-report.md`
              )
            }
          >
            <Download size={12} />
            Markdown 报告
          </button>
        </div>
      </div>

      <div className="qs-row">
        {(
          [
            ["ALL", `全部发现 (${summary.total})`, ""],
            ["CRITICAL", `高危 (${summary.critical})`, "critical"],
            ["HIGH", `较高 (${summary.high})`, "high"],
            ["MEDIUM", `待迁移 (${summary.medium})`, "medium"],
            ["SAFE", `已抗量子 (${summary.safe})`, "safe"],
          ] as const
        ).map(([key, label, tone]) => (
          <button
            key={key}
            type="button"
            className={`qs-btn sm ${severityFilter === key ? "primary" : ""}`}
            onClick={() => onChangeFilter(key)}
          >
            {tone && (
              <span
                className={`qs-dot ${tone === "safe" ? "online" : tone === "critical" ? "error" : "warn"}`}
              />
            )}
            {label}
          </button>
        ))}
      </div>

      <div className="qs-table-wrap">
        <table className="qs-table">
          <thead>
            <tr>
              <th style={{ width: 28 }}></th>
              <th>位置 (文件:行号)</th>
              <th>检测算法</th>
              <th>风险等级</th>
              <th>Shor / Grover 威胁说明</th>
              <th>目标迁移算法</th>
            </tr>
          </thead>
          <tbody>
            {filteredFindings.length === 0 ? (
              <tr>
                <td
                  colSpan={6}
                  style={{ textAlign: "center", color: "var(--text-muted)" }}
                >
                  当前筛选条件下无匹配密码资产记录
                </td>
              </tr>
            ) : (
              filteredFindings.map((f) => {
                const expanded = Boolean(expandedIds[f.id]);
                return (
                  <React.Fragment key={f.id}>
                    <tr
                      className={`clickable ${expanded ? "selected" : ""}`}
                      onClick={() => onToggleFinding(f)}
                    >
                      <td>
                        {expanded ? (
                          <ChevronDown size={14} />
                        ) : (
                          <ChevronRight size={14} />
                        )}
                      </td>
                      <td className="qs-mono" style={{ fontSize: 11.5 }}>
                        {f.file_path}:{f.line}
                      </td>
                      <td className="qs-mono" style={{ fontWeight: 600 }}>
                        {f.algorithm}
                      </td>
                      <td>
                        <span className={`qs-pill ${riskPillClass(f.severity)}`}>
                          {riskLabelZh(f.severity)}
                        </span>
                      </td>
                      <td style={{ maxWidth: 420 }}>
                        <div style={{ fontWeight: 500 }}>{f.quantum_threat}</div>
                        <div
                          style={{ fontSize: 11, color: "var(--text-muted)" }}
                        >
                          {f.rationale_zh}
                        </div>
                      </td>
                      <td className="qs-mono" style={{ color: "var(--accent)" }}>
                        {f.recommended_algorithm}
                      </td>
                    </tr>
                    {expanded && (
                      <tr>
                        <td
                          colSpan={6}
                          style={{ background: "var(--bg-inset)", padding: 12 }}
                        >
                          <div className="qs-col" style={{ gap: 8 }}>
                            <span
                              className="qs-mono"
                              style={{
                                fontSize: 11.5,
                                color: "var(--text-secondary)",
                              }}
                            >
                              CWE: {f.cwe || "CWE-327"} | 类别: {f.category} |
                              命中源码: {f.matched_line}
                            </span>
                            <DiffCodeBlock
                              beforeCode={f.patch_before}
                              afterCode={f.patch_after}
                            />
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
};
