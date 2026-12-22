import React, { useEffect, useMemo, useState } from "react";
import { ExternalLink, GitCompare, Play, RefreshCw, Search, Shield, X } from "lucide-react";
import { useWorkspace } from "../../store/WorkspaceContext";
import { CloudJobRecord } from "../../types/cloud";
import { fetchApiKeysSummary, submitCloudJob } from "../../engine/apiClient";
import { formatJobStatus, JobInspectorDrawer, KpiCard, StatusPill } from "../../components/ui/Primitives";

function extractDistribution(job: CloudJobRecord): Record<string, number> {
  const res = job.result ?? {};
  const raw = (res.mitigated_probabilities ?? res.probabilities ?? res.counts ?? {}) as Record<string, number>;
  const entries = Object.entries(raw)
    .map(([k, v]) => [k, Number(v)] as const)
    .filter(([, v]) => Number.isFinite(v) && v > 0);
  const sum = entries.reduce((acc, [, v]) => acc + v, 0);
  if (sum <= 0) return {};
  const normalize = sum > 1.05 ? sum : 1;
  const out: Record<string, number> = {};
  entries.forEach(([k, v]) => {
    out[k] = v / normalize;
  });
  return out;
}

const CompareRunsModal: React.FC<{ jobs: [CloudJobRecord, CloudJobRecord]; onClose: () => void }> = ({ jobs, onClose }) => {
  const [a, b] = jobs;
  const distA = extractDistribution(a);
  const distB = extractDistribution(b);
  const keys = Array.from(new Set([...Object.keys(distA), ...Object.keys(distB)]))
    .sort((k1, k2) => Math.max(distB[k2] ?? 0, distA[k2] ?? 0) - Math.max(distB[k1] ?? 0, distA[k1] ?? 0))
    .slice(0, 10);

  const maxP = Math.max(0.05, ...keys.map((k) => Math.max(distA[k] ?? 0, distB[k] ?? 0)));
  const latA = a.elapsed_ms ?? 0;
  const latB = b.elapsed_ms ?? 0;
  const latDelta = latB - latA;

  return (
    <div className="qv-modal-backdrop" onClick={onClose}>
      <div
        className="qv-cmd-modal"
        style={{ width: "min(760px, 94vw)", maxHeight: "86vh", overflowY: "auto" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="qv-drawer-head">
          <div className="qv-row">
            <GitCompare size={15} color="var(--accent-bright)" />
            <span style={{ fontSize: 14, fontWeight: 650 }}>对比两次云端运行</span>
          </div>
          <button type="button" className="qv-icon-btn" onClick={onClose} aria-label="关闭对比弹窗">
            <X size={14} />
          </button>
        </div>

        <div style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="qv-grid-2" style={{ gap: 12 }}>
            <div className="qv-card-elevated" style={{ borderLeft: "3px solid var(--accent)" }}>
              <div className="qv-mono" style={{ fontSize: 11, color: "var(--accent-bright)" }}>运行 A · {a.job_id}</div>
              <div style={{ fontSize: 13.5, fontWeight: 600, marginTop: 2 }}>{a.job_name}</div>
              <div className="qv-mono" style={{ fontSize: 11.5, color: "var(--text-secondary)", marginTop: 4 }}>
                {a.backend_id} · {a.job_type} · {latA.toFixed(2)} ms
              </div>
            </div>
            <div className="qv-card-elevated" style={{ borderLeft: "3px solid var(--emerald)" }}>
              <div className="qv-mono" style={{ fontSize: 11, color: "var(--emerald)" }}>运行 B · {b.job_id}</div>
              <div style={{ fontSize: 13.5, fontWeight: 600, marginTop: 2 }}>{b.job_name}</div>
              <div className="qv-mono" style={{ fontSize: 11.5, color: "var(--text-secondary)", marginTop: 4 }}>
                {b.backend_id} · {b.job_type} · {latB.toFixed(2)} ms
              </div>
            </div>
          </div>

          <div className="qv-kpi-grid-3">
            <KpiCard label="运行 A 耗时" value={`${latA.toFixed(2)} ms`} tone="blue" inset />
            <KpiCard label="运行 B 耗时" value={`${latB.toFixed(2)} ms`} tone="emerald" inset />
            <KpiCard
              label="耗时差 (B - A)"
              value={`${latDelta >= 0 ? "+" : ""}${latDelta.toFixed(2)} ms`}
              tone={latDelta <= 0 ? "emerald" : "amber"}
              inset
            />
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div className="qv-row" style={{ justifyContent: "space-between" }}>
              <span className="qv-card-title">采样概率分布叠加对比</span>
              <div className="qv-row" style={{ fontSize: 11, fontFamily: "var(--font-mono)" }}>
                <span style={{ color: "var(--accent-bright)" }}>■ 运行 A</span>
                <span style={{ color: "var(--emerald)" }}>■ 运行 B</span>
              </div>
            </div>

            {keys.length === 0 ? (
              <div style={{ padding: 16, textAlign: "center", color: "var(--text-muted)" }}>
                所选两次作业均不含比特串测量概率分布。
              </div>
            ) : (
              <svg
                viewBox="0 0 640 210"
                style={{
                  width: "100%",
                  height: 210,
                  borderRadius: "var(--radius-sm)",
                  background: "var(--chart-surface)",
                  border: "1px solid var(--border-hairline)",
                }}
              >
                {[0, 0.25, 0.5, 0.75, 1].map((f) => {
                  const y = 20 + 152 * (1 - f);
                  return (
                    <g key={f}>
                      <line x1={48} y1={y} x2={624} y2={y} stroke="var(--chart-grid)" />
                      <text x={42} y={y + 3.5} textAnchor="end" fontSize={10} fontFamily="var(--font-mono)" fill="var(--chart-axis)">
                        {(maxP * f * 100).toFixed(0)}%
                      </text>
                    </g>
                  );
                })}
                {keys.map((k, idx) => {
                  const slot = 576 / keys.length;
                  const cx = 48 + slot * (idx + 0.5);
                  const bw = Math.min(20, Math.max(7, slot * 0.34));
                  const pA = distA[k] ?? 0;
                  const pB = distB[k] ?? 0;
                  const hA = Math.max(1.5, (pA / maxP) * 152);
                  const hB = Math.max(1.5, (pB / maxP) * 152);
                  const ketLbl = k.startsWith("|") ? k : `|${k}>`;
                  return (
                    <g key={k}>
                      <title>{`${ketLbl}: 运行 A=${(pA * 100).toFixed(2)}%, 运行 B=${(pB * 100).toFixed(2)}%`}</title>
                      <rect x={cx - bw - 1.5} y={172 - hA} width={bw} height={hA} rx={2} fill="var(--accent)" fillOpacity={0.9} />
                      <rect x={cx + 1.5} y={172 - hB} width={bw} height={hB} rx={2} fill="var(--emerald)" fillOpacity={0.9} />
                      <text x={cx} y={194} textAnchor="middle" fontSize={10} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
                        {ketLbl.length > 9 ? `${ketLbl.slice(0, 8)}..` : ketLbl}
                      </text>
                    </g>
                  );
                })}
              </svg>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export const WorkloadLedger: React.FC = () => {
  const { jobs, wsConnected, telemetry, activeBackendId, activeQasm, activeCircuitName, fleet, refreshJobs, openInStudio } = useWorkspace();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [backendFilter, setBackendFilter] = useState("ALL");
  const [selectedJob, setSelectedJob] = useState<CloudJobRecord | null>(null);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [apiKeys, setApiKeys] = useState<Array<{ tenant_id: string; role: string; rate_limit_rpm: number; key_prefix?: string }>>([]);

  useEffect(() => {
    fetchApiKeysSummary().then(setApiKeys);
  }, []);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return jobs.filter((j) => {
      if (statusFilter !== "ALL" && j.status !== statusFilter) return false;
      if (backendFilter !== "ALL" && j.backend_id !== backendFilter) return false;
      if (q && !j.job_id.toLowerCase().includes(q) && !j.job_name.toLowerCase().includes(q) && !j.job_type.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [jobs, search, statusFilter, backendFilter]);

  const toggleCompare = (jobId: string) => {
    setCompareIds((prev) => {
      if (prev.includes(jobId)) return prev.filter((id) => id !== jobId);
      if (prev.length >= 2) return [prev[1], jobId];
      return [...prev, jobId];
    });
  };

  const comparedPair = useMemo<[CloudJobRecord, CloudJobRecord] | null>(() => {
    if (compareIds.length !== 2) return null;
    const jA = jobs.find((j) => j.job_id === compareIds[0]);
    const jB = jobs.find((j) => j.job_id === compareIds[1]);
    return jA && jB ? [jA, jB] : null;
  }, [compareIds, jobs]);

  const handleQuickSubmit = async (jobType: string) => {
    setSubmitting(true);
    try {
      await submitCloudJob({
        job_type: jobType,
        job_name: jobType === "CIRCUIT_QASM" ? activeCircuitName : `${jobType.toLowerCase()}_batch`,
        backend_id: activeBackendId,
        priority: 7,
        qasm: activeQasm,
      });
      await refreshJobs();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="qv-grid-main-side">
        {/* 持久化作业台账 */}
        <section className="qv-card">
          <div className="qv-card-head">
            <div className="qv-row">
              <span className="qv-card-title">持久化作业台账</span>
              <StatusPill label={wsConnected ? "/ws/jobs 实时流" : "HTTP 轮询"} tone={wsConnected ? "emerald" : "amber"} dot />
            </div>

            <div className="qv-row" style={{ gap: 6 }}>
              <button
                type="button"
                className={`qv-btn sm ${comparedPair ? "primary" : ""}`}
                disabled={!comparedPair}
                onClick={() => setCompareOpen(true)}
                title="勾选 2 条作业记录，横向对比运行耗时与测量概率分布"
              >
                <GitCompare size={12} />
                <span>对比两次运行 ({compareIds.length}/2)</span>
              </button>
              <button type="button" className="qv-btn sm" onClick={() => refreshJobs()}>
                <RefreshCw size={12} />
                <span>刷新</span>
              </button>
              <button type="button" className="qv-btn sm primary" disabled={submitting} onClick={() => handleQuickSubmit("CIRCUIT_QASM")}>
                <Play size={12} />
                <span>运行当前线路</span>
              </button>
              <button type="button" className="qv-btn sm" disabled={submitting} onClick={() => handleQuickSubmit("STABILIZER_GHZ")}>
                <span>100Q GHZ 作业</span>
              </button>
            </div>
          </div>

          <div className="qv-row" style={{ gap: 8 }}>
            <div style={{ position: "relative", flex: 1, minWidth: 180 }}>
              <Search size={13} color="var(--text-muted)" style={{ position: "absolute", left: 9, top: 8.5 }} />
              <input
                className="qv-input"
                style={{ width: "100%", paddingLeft: 28 }}
                placeholder="按作业 ID、名称或作业类型筛选..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <select className="qv-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="按状态筛选">
              <option value="ALL">全部状态</option>
              <option value="COMPLETED">已完成</option>
              <option value="RUNNING">运行中</option>
              <option value="QUEUED">排队中</option>
              <option value="FAILED">失败</option>
            </select>
            <select className="qv-select qv-mono" value={backendFilter} onChange={(e) => setBackendFilter(e.target.value)} aria-label="按后端筛选">
              <option value="ALL">全部后端</option>
              {Object.keys(fleet).map((id) => (
                <option key={id} value={id}>
                  {id}
                </option>
              ))}
            </select>
          </div>

          <div className="qv-table-wrap">
            <table className="qv-table compact">
              <thead>
                <tr>
                  <th style={{ width: 32 }}>对比</th>
                  <th>作业 ID</th>
                  <th>作业名称</th>
                  <th>类型</th>
                  <th>仿真架构</th>
                  <th>状态</th>
                  <th style={{ textAlign: "right" }}>耗时</th>
                </tr>
              </thead>
              <tbody>
                {filtered.length === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ textAlign: "center", padding: "22px 10px", color: "var(--text-muted)" }}>
                      暂无符合筛选条件的作业记录。
                    </td>
                  </tr>
                ) : (
                  filtered.map((job) => {
                    const checked = compareIds.includes(job.job_id);
                    return (
                      <tr key={job.job_id} className="clickable" onClick={() => setSelectedJob(job)}>
                        <td onClick={(e) => e.stopPropagation()}>
                          <input
                            type="checkbox"
                            checked={checked}
                            aria-label={`选择 ${job.job_id} 用于对比`}
                            onChange={() => toggleCompare(job.job_id)}
                          />
                        </td>
                        <td className="qv-mono" style={{ color: "var(--accent-bright)", whiteSpace: "nowrap" }} title={job.job_id}>
                          {job.job_id.length > 14 ? `${job.job_id.slice(0, 14)}` : job.job_id}
                        </td>
                        <td style={{ maxWidth: 165, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={job.job_name}>
                          {job.job_name}
                        </td>
                        <td className="qv-mono" style={{ whiteSpace: "nowrap" }}>{job.job_type}</td>
                        <td className="qv-mono" style={{ whiteSpace: "nowrap" }}>{job.backend_id}</td>
                        <td style={{ whiteSpace: "nowrap" }}>
                          <StatusPill
                            label={formatJobStatus(job.status)}
                            tone={job.status === "COMPLETED" ? "emerald" : job.status === "FAILED" ? "rose" : "blue"}
                            dot
                          />
                        </td>
                        <td className="qv-mono" style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                          {job.elapsed_ms !== undefined ? `${job.elapsed_ms.toFixed(2)} ms` : "—"}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>

        {/* 多租户配额与权限 */}
        <aside className="qv-card">
          <div className="qv-card-head">
            <div className="qv-card-title">
              <Shield size={14} color="var(--accent-bright)" />
              <span>多租户配额与权限</span>
            </div>
          </div>

          <div className="qv-card-elevated" style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 12 }}>
            <div className="qv-row" style={{ justifyContent: "space-between" }}>
              <span style={{ color: "var(--text-muted)" }}>持久化存储引擎</span>
              <span className="qv-mono">{telemetry?.storage.db_driver ?? "sqlite-wal"}</span>
            </div>
            <div className="qv-row" style={{ justifyContent: "space-between" }}>
              <span style={{ color: "var(--text-muted)" }}>活跃租户数</span>
              <span className="qv-mono">{telemetry?.storage.active_tenants ?? 1}</span>
            </div>
            <div className="qv-row" style={{ justifyContent: "space-between" }}>
              <span style={{ color: "var(--text-muted)" }}>网关累计请求</span>
              <span className="qv-mono">{telemetry?.http_requests_total ?? 0}</span>
            </div>
            <div className="qv-row" style={{ justifyContent: "space-between" }}>
              <span style={{ color: "var(--text-muted)" }}>WebSocket 连接数</span>
              <span className="qv-mono">{telemetry?.ws_active_connections ?? (wsConnected ? 1 : 0)}</span>
            </div>
          </div>

          <div>
            <div className="qv-card-title" style={{ marginBottom: 8 }}>已签发 API Key 与 RBAC 角色</div>
            <div className="qv-table-wrap">
              <table className="qv-table">
                <thead>
                  <tr>
                    <th>租户标识</th>
                    <th>角色</th>
                    <th>限流配额</th>
                  </tr>
                </thead>
                <tbody>
                  {apiKeys.map((k, idx) => (
                    <tr key={idx}>
                      <td className="qv-mono">{k.tenant_id}</td>
                      <td>
                        <StatusPill label={k.role === "admin" ? "管理员" : "研究员"} tone={k.role === "admin" ? "blue" : "default"} />
                      </td>
                      <td className="qv-mono">{k.rate_limit_rpm} 次/分</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="qv-row" style={{ paddingTop: 6, borderTop: "1px solid var(--border-hairline)" }}>
            <a href="/metrics" target="_blank" rel="noreferrer" className="qv-btn sm" style={{ textDecoration: "none" }}>
              <span>Prometheus /metrics</span>
              <ExternalLink size={11} />
            </a>
            <a href="/docs" target="_blank" rel="noreferrer" className="qv-btn sm" style={{ textDecoration: "none" }}>
              <span>OpenAPI /docs</span>
              <ExternalLink size={11} />
            </a>
          </div>
        </aside>
      </div>

      <JobInspectorDrawer
        job={selectedJob}
        onClose={() => setSelectedJob(null)}
        onReplayed={() => refreshJobs()}
        onOpenInStudio={(qasm, name) => openInStudio(qasm, name)}
      />

      {compareOpen && comparedPair && <CompareRunsModal jobs={comparedPair} onClose={() => setCompareOpen(false)} />}
    </div>
  );
};
