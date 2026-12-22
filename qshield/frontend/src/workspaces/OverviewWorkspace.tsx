import React, { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  Bitcoin,
  Cpu,
  FileSearch,
  KeyRound,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { qshieldApi } from "../api/client";
import type { WorkbenchId } from "../components/ShellTopbar";
import {
  AlgorithmRiskDonutChart,
  riskPillClass,
} from "../components/VisualCharts";
import type {
  AuditEventItem,
  ComplianceAssessResponse,
  OverviewSummary,
} from "../types/qshield";
import { OverviewMoscaPanel } from "./OverviewMoscaPanel";

interface OverviewWorkspaceProps {
  overview: OverviewSummary | null;
  liveEvents: AuditEventItem[];
  loading: boolean;
  onRefresh: () => void;
  onNavigate: (id: WorkbenchId) => void;
}

export const OverviewWorkspace: React.FC<OverviewWorkspaceProps> = ({
  overview,
  liveEvents,
  loading,
  onRefresh,
  onNavigate,
}) => {
  const [xYears, setXYears] = useState(7);
  const [yYears, setYYears] = useState(3);
  const [zYears, setZYears] = useState(8);
  const [compliance, setCompliance] = useState<ComplianceAssessResponse | null>(
    null
  );
  const [assessBusy, setAssessBusy] = useState(false);

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(async () => {
      setAssessBusy(true);
      try {
        const res = await qshieldApi.assessCompliance({
          data_shelf_life_years: xYears,
          migration_years: yYears,
          crqc_horizon_years: zYears,
        });
        if (active) setCompliance(res);
      } catch {
        // Keep previous assessment on transient error
      } finally {
        if (active) setAssessBusy(false);
      }
    }, 180);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [xYears, yYears, zYears]);

  const mergedEvents: AuditEventItem[] = (() => {
    const base = overview?.recent_events || [];
    const seen = new Set<string>();
    const out: AuditEventItem[] = [];
    for (const ev of [...liveEvents, ...base]) {
      const k = ev.entry_hash || `${ev.seq}-${ev.id}`;
      if (!seen.has(k)) {
        seen.add(k);
        out.push(ev);
      }
    }
    return out.slice(0, 10);
  })();

  const readinessScore = overview?.pqc_readiness_score ?? 0;
  const readinessGrade = overview?.readiness_grade ?? "-";
  const auditValid = overview?.audit_chain?.valid ?? true;
  const enginesReady = overview?.native_core?.engines_ready ?? 0;
  const enginesTotal = overview?.native_core?.engines_total ?? 7;
  const simdIsa = overview?.native_core?.simd_isa || "AVX2+OpenMP";

  return (
    <div className="qs-container">
      <div className="qs-page-head">
        <div>
          <h1 className="qs-page-title">安全态势与合规总览</h1>
          <p className="qs-page-desc">
            抗量子密码就绪度评估、Mosca 先窃取后解密 (HNDL) 风险窗口与 NIST IR 8547 / CNSA 2.0 合规全景
          </p>
        </div>
        <div className="qs-row">
          <button
            type="button"
            className="qs-btn"
            onClick={onRefresh}
            disabled={loading}
          >
            <RefreshCw size={13} />
            刷新遥测
          </button>
          <button
            type="button"
            className="qs-btn primary"
            onClick={() => onNavigate("scanner")}
          >
            <FileSearch size={13} />
            立即扫描代码库
          </button>
        </div>
      </div>

      {/* 5-Card Executive KPI Strip */}
      <div className="qs-kpi-strip">
        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>抗量子就绪度评分</span>
            <span
              className={`qs-pill ${readinessScore >= 75 ? "safe" : readinessScore >= 50 ? "high" : "critical"}`}
            >
              等级 {readinessGrade}
            </span>
          </div>
          <div className="qs-kpi-value">
            {readinessScore.toFixed(1)}{" "}
            <span style={{ fontSize: 12, color: "var(--text-muted)" }}>/ 100</span>
          </div>
          <div className="qs-kpi-sub">
            累计扫描 {overview?.total_scans ?? 0} 次 | 活跃证书{" "}
            {overview?.active_certs_count ?? 0}
          </div>
        </div>

        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>托管 PQC 密钥数</span>
            <KeyRound size={14} style={{ color: "var(--accent)" }} />
          </div>
          <div className="qs-kpi-value">{overview?.managed_keys_active ?? 0}</div>
          <div className="qs-kpi-sub">
            总计 {overview?.managed_keys_total ?? 0} | 已吊销{" "}
            {overview?.managed_keys_revoked ?? 0}
          </div>
        </div>

        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>已审计受威胁加密点</span>
            <ShieldAlert size={14} style={{ color: "var(--risk-critical)" }} />
          </div>
          <div
            className="qs-kpi-value"
            style={{
              color:
                (overview?.vulnerable_findings_count ?? 0) > 0
                  ? "var(--risk-high)"
                  : "var(--risk-safe)",
            }}
          >
            {overview?.vulnerable_findings_count ?? 0}
          </div>
          <div className="qs-kpi-sub">
            高危 {overview?.critical_findings_count ?? 0} / 较高{" "}
            {overview?.high_findings_count ?? 0} / 安全{" "}
            {overview?.safe_findings_count ?? 0}
          </div>
        </div>

        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>审计链完整性状态</span>
            <ShieldCheck
              size={14}
              style={{
                color: auditValid ? "var(--risk-safe)" : "var(--risk-critical)",
              }}
            />
          </div>
          <div
            className="qs-kpi-value"
            style={{
              fontSize: 15,
              color: auditValid ? "var(--risk-safe)" : "var(--risk-critical)",
            }}
          >
            {auditValid ? "SHA-256 校验通过" : "哈希链异常"}
          </div>
          <div className="qs-kpi-sub">
            链长度 {overview?.audit_chain?.entries_count ?? 0} |{" "}
            {(overview?.audit_chain?.head_hash || "genesis").slice(0, 12)}
          </div>
        </div>

        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>C++20 密码引擎状态</span>
            <Cpu size={14} style={{ color: "var(--teal)" }} />
          </div>
          <div className="qs-kpi-value" style={{ fontSize: 15.5 }}>
            {enginesReady}/{enginesTotal} {simdIsa}
          </div>
          <div className="qs-kpi-sub">
            {overview?.native_core?.threads ?? 0} 线程 | KAT 自检
            {overview?.native_core?.self_test_passed ? "通过" : "待检"}
          </div>
        </div>
      </div>

      {/* Dual Pane: Algorithm Distribution + Mosca HNDL Interactive Timeline */}
      <div className="qs-grid-2">
        <section className="qs-card">
          <div className="qs-card-head">
            <span className="qs-card-title">
              <ShieldCheck size={15} style={{ color: "var(--accent)" }} />
              密码算法风险分布全景
            </span>
            <span className="qs-card-subtitle">
              高危 RSA/SHA-1 与待迁移 ECC 对比已抗量子算法
            </span>
          </div>

          <AlgorithmRiskDonutChart
            items={overview?.algorithm_distribution || []}
            score={readinessScore}
            grade={readinessGrade}
          />

          <div
            className="qs-card-elevated qs-col"
            style={{ gap: 8, marginTop: 4 }}
          >
            <div className="qs-between">
              <span className="qs-label" style={{ color: "var(--text-primary)" }}>
                快捷安全工作流入口
              </span>
              <span className="qs-card-subtitle">零信任抗量子迁移高频操作</span>
            </div>
            <div className="qs-row">
              <button
                type="button"
                className="qs-btn"
                onClick={() => onNavigate("scanner")}
              >
                <FileSearch size={13} />
                立即扫描代码库
              </button>
              <button
                type="button"
                className="qs-btn"
                onClick={() => onNavigate("kms")}
              >
                <KeyRound size={13} />
                签发托管密钥
              </button>
              <button
                type="button"
                className="qs-btn"
                onClick={() => onNavigate("gateway")}
              >
                <Lock size={13} />
                混合加密实测
              </button>
              <button
                type="button"
                className="qs-btn"
                onClick={() => onNavigate("bitcoin")}
              >
                <Bitcoin size={13} />
                比特币 UTXO 量子审计
              </button>
            </div>
          </div>
        </section>

        <OverviewMoscaPanel
          xYears={xYears}
          yYears={yYears}
          zYears={zYears}
          assessBusy={assessBusy}
          compliance={compliance}
          overview={overview}
          onChangeX={setXYears}
          onChangeY={setYYears}
          onChangeZ={setZYears}
        />
      </div>

      {/* Live Audit Stream + Priority Remediation Roadmap */}
      <div className="qs-grid-main-side">
        <section className="qs-card">
          <div className="qs-card-head">
            <span className="qs-card-title">
              <Activity size={15} style={{ color: "var(--accent)" }} />
              近期安全审计事件实时流
            </span>
            <button
              type="button"
              className="qs-btn sm"
              onClick={() => onNavigate("kms")}
            >
              查看完整哈希链
              <ArrowRight size={12} />
            </button>
          </div>
          <div className="qs-table-wrap">
            <table className="qs-table" style={{ tableLayout: "fixed" }}>
              <colgroup>
                <col style={{ width: 46 }} />
                <col style={{ width: 116 }} />
                <col style={{ width: 92 }} />
                <col />
                <col style={{ width: 88 }} />
              </colgroup>
              <thead>
                <tr>
                  <th>序号</th>
                  <th>操作</th>
                  <th>资源</th>
                  <th>审计详情</th>
                  <th>哈希摘要</th>
                </tr>
              </thead>
              <tbody>
                {mergedEvents.length === 0 ? (
                  <tr>
                    <td
                      colSpan={5}
                      style={{ textAlign: "center", color: "var(--text-muted)" }}
                    >
                      暂无安全审计记录
                    </td>
                  </tr>
                ) : (
                  mergedEvents.map((ev) => (
                    <tr key={`${ev.seq}-${ev.entry_hash}`}>
                      <td className="qs-mono">#{ev.seq}</td>
                      <td style={{ overflow: "hidden" }}>
                        <span
                          className="qs-pill teal"
                          title={ev.action}
                          style={{
                            maxWidth: "100%",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                          }}
                        >
                          {ev.action}
                        </span>
                      </td>
                      <td
                        className="qs-mono"
                        title={ev.resource_id}
                        style={{
                          fontSize: 11,
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {ev.resource_id}
                      </td>
                      <td
                        title={ev.detail_zh}
                        style={{
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {ev.detail_zh}
                      </td>
                      <td
                        className="qs-mono"
                        title={ev.entry_hash}
                        style={{
                          fontSize: 11,
                          color: "var(--text-muted)",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {(ev.entry_hash || "").slice(0, 10)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="qs-card">
          <div className="qs-card-head">
            <span className="qs-card-title">抗量子优先迁移路线图</span>
            <span className="qs-card-subtitle">按 HNDL 暴露面排序</span>
          </div>
          <div className="qs-col" style={{ gap: 8 }}>
            {(compliance?.roadmap || []).slice(0, 5).map((step, idx) => (
              <div
                key={`${step.phase}-${idx}`}
                className="qs-card-elevated qs-col"
                style={{ gap: 4, padding: "10px 12px" }}
              >
                <div className="qs-between">
                  <span style={{ fontWeight: 600, fontSize: 12 }}>
                    {step.phase} · {step.title}
                  </span>
                  <span className={`qs-pill ${riskPillClass(step.priority)}`}>
                    {step.priority}
                  </span>
                </div>
                <span style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
                  {step.action}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
};
