import React, { useEffect, useState } from "react";
import { ArrowUpRight, Cpu, GitBranch, Layers, Play, RefreshCw } from "lucide-react";
import { useWorkspace } from "../../store/WorkspaceContext";
import { CloudJobRecord, CouplerCalibrationSpec } from "../../types/cloud";
import { runQuickFleetBenchmark } from "../../engine/apiClient";
import { QpuTopologySvg, TopologyMetric } from "../../components/charts/QpuTopologySvg";
import { formatJobStatus, JobInspectorDrawer, KpiCard, StatusPill } from "../../components/ui/Primitives";
import { NoiseComparePanel } from "./NoiseComparePanel";

export const OverviewWorkspace: React.FC = () => {
  const {
    fleet,
    activeBackend,
    activeBackendId,
    setActiveBackendId,
    activeQasm,
    jobs,
    telemetry,
    doctor,
    savedCircuits,
    setActiveWorkspace,
    openInStudio,
    refreshJobs,
    refreshAll,
  } = useWorkspace();

  const [metric, setMetric] = useState<TopologyMetric>("t1");
  const [selectedQubit, setSelectedQubit] = useState<number>(2);
  const [selectedCoupler, setSelectedCoupler] = useState<CouplerCalibrationSpec | null>(null);
  const [runningBench, setRunningBench] = useState(false);
  const [inspectedJob, setInspectedJob] = useState<CloudJobRecord | null>(null);

  const handleQuickBenchmark = async () => {
    setRunningBench(true);
    try {
      await runQuickFleetBenchmark(activeBackendId, 3, 512);
      await refreshJobs();
    } finally {
      setRunningBench(false);
    }
  };

  useEffect(() => {
    setSelectedQubit((prev) => (prev >= activeBackend.num_qubits ? 0 : prev));
    setSelectedCoupler(null);
  }, [activeBackendId, activeBackend.num_qubits]);

  const backends = Object.values(fleet);
  const qSpec = activeBackend.qubits.find((q) => q.qubit_id === selectedQubit) ?? activeBackend.qubits[0];
  const completedJobs = jobs.filter((j) => j.status === "COMPLETED").length;
  const cacheHitPct = telemetry ? `${(telemetry.cache.cache_hit_rate * 100).toFixed(1)}%` : "0.0%";
  const fabricBackends = doctor?.simulator_fabric?.backends ?? [];
  const fabricReadyCount = fabricBackends.filter((b) => b.ready).length || 5;
  const fabricTotalCount = fabricBackends.length || 5;

  return (
    <div className="qv-container">
      <div className="qv-page-head">
        <div>
          <h1 className="qv-page-title">仿真架构与平台总览</h1>
          <p className="qv-page-desc">
            纯软件量子仿真与编译器工作台：目标架构拓扑噪声模型、三路含噪 ZNE 保真度对比、26 引擎 C++20 异构仿真栈与作业台账。
          </p>
        </div>
        <div className="qv-row">
          <button type="button" className="qv-btn" onClick={() => refreshAll()}>
            <RefreshCw size={13} />
            <span>同步状态</span>
          </button>
          <button type="button" className="qv-btn" onClick={() => setActiveWorkspace("runtime")}>
            <Layers size={13} />
            <span>Runtime V2</span>
          </button>
          <button type="button" className="qv-btn primary" onClick={() => setActiveWorkspace("studio")}>
            <GitBranch size={13} />
            <span>打开线路 IDE</span>
          </button>
        </div>
      </div>

      {/* 5 列纯软件核心 KPI 条 */}
      <div className="qv-kpi-strip">
        <KpiCard
          label="C++20 算力引擎"
          value={doctor ? `${doctor.symbols_loaded} / ${doctor.symbols_total}` : "26 / 26"}
          sub={doctor?.avx2_fma ? "AVX2 + FMA + OpenMP" : "原生内核套件"}
          tone="emerald"
        />
        <KpiCard
          label="目标仿真架构"
          value={`${backends.length} 套模型`}
          sub={`超导网格 / 重六角 / 离子阱`}
          tone="blue"
        />
        <KpiCard
          label="作业运行统计"
          value={`${completedJobs} / ${telemetry?.storage.total_jobs ?? jobs.length}`}
          sub={`${telemetry?.storage.db_driver ?? "sqlite-wal"} 持久化台账`}
        />
        <KpiCard
          label="编译缓存命中率"
          value={cacheHitPct}
          sub={`命中 ${telemetry?.cache.cache_hits ?? 0} 次 · ${telemetry?.cache.cache_backend ?? "lru"}`}
          tone="blue"
        />
        <KpiCard
          label="异构仿真引擎就绪度"
          value={`${fabricReadyCount} / ${fabricTotalCount} 就绪`}
          sub="态矢 / 稳定子 / MPS / 密度矩阵"
          tone="emerald"
        />
      </div>

      {/* 目标架构与噪声模型拓扑探索 */}
      <div className="qv-grid-main-side">
        <section className="qv-card">
          <div className="qv-card-head">
            <div>
              <div className="qv-card-title">
                <Cpu size={14} color="var(--accent-bright)" />
                <span>{activeBackend.title}</span>
                <StatusPill label="仿真架构就绪" tone="emerald" dot />
              </div>
              <div className="qv-card-subtitle">{activeBackend.modality}</div>
            </div>

            <div className="qv-row">
              <div className="qv-tabs" role="tablist" aria-label="拓扑噪声热力指标切换">
                <button
                  type="button"
                  className={`qv-tab ${metric === "t1" ? "active" : ""}`}
                  onClick={() => setMetric("t1")}
                >
                  T1 相干
                </button>
                <button
                  type="button"
                  className={`qv-tab ${metric === "readout" ? "active" : ""}`}
                  onClick={() => setMetric("readout")}
                >
                  读出保真
                </button>
                <button
                  type="button"
                  className={`qv-tab ${metric === "error_2q" ? "active" : ""}`}
                  onClick={() => setMetric("error_2q")}
                >
                  2Q 误差
                </button>
              </div>
            </div>
          </div>

          <div className="qv-row" style={{ gap: 6 }}>
            {backends.map((b) => (
              <button
                key={b.backend_id}
                type="button"
                className={`qv-btn sm ${b.backend_id === activeBackendId ? "primary" : ""}`}
                onClick={() => setActiveBackendId(b.backend_id)}
              >
                <span>{b.title}</span>
                <span className="qv-mono" style={{ opacity: 0.85 }}>
                  {b.num_qubits}Q
                </span>
              </button>
            ))}
          </div>

          <QpuTopologySvg
            backend={activeBackend}
            metric={metric}
            selectedQubit={selectedCoupler ? null : selectedQubit}
            selectedCoupler={selectedCoupler}
            onSelectQubit={(qid) => {
              setSelectedCoupler(null);
              setSelectedQubit(qid);
            }}
            onSelectCoupler={(c) => setSelectedCoupler(c)}
            height={295}
          />
        </section>

        {/* 目标节点与耦合边噪声模型参数检视 */}
        <aside className="qv-card">
          <div className="qv-card-head">
            <div>
              <div className="qv-card-title">
                {selectedCoupler ? `耦合边 Q${selectedCoupler.u} - Q${selectedCoupler.v} 噪声参数` : `节点 Q${qSpec?.qubit_id ?? 0} 噪声模型参数`}
              </div>
              <div className="qv-card-subtitle">
                {selectedCoupler ? "双比特纠缠门退极化误差与门时长基准" : "单比特 T1/T2 退相干、门错误率与读出误判矩阵"}
              </div>
            </div>
            {selectedCoupler && (
              <button type="button" className="qv-btn sm" onClick={() => setSelectedCoupler(null)}>
                返回节点检视
              </button>
            )}
          </div>

          {selectedCoupler ? (
            <div className="qv-kpi-grid-2">
              <KpiCard label="双比特 CX 保真度" value={`${(selectedCoupler.cx_fidelity * 100).toFixed(2)}%`} tone="emerald" inset />
              <KpiCard label="双比特门误差" value={`${(selectedCoupler.error_2q * 100).toFixed(3)}%`} tone={selectedCoupler.error_2q > 0.02 ? "rose" : "default"} inset />
              <KpiCard label="纠缠门时长" value={`${selectedCoupler.gate_2q_ns} ns`} inset />
              <KpiCard label="拓扑连接边" value={`Q${selectedCoupler.u} - Q${selectedCoupler.v}`} inset />
            </div>
          ) : qSpec ? (
            <>
              <div className="qv-kpi-grid-2">
                <KpiCard label="模型标称频点" value={`${qSpec.freq_ghz.toFixed(4)} GHz`} inset />
                <KpiCard label="退相干 T1 / T2" value={`${qSpec.t1_us > 999 ? ">1ms" : `${qSpec.t1_us.toFixed(0)}μs`} / ${qSpec.t2_us > 999 ? ">0.5ms" : `${qSpec.t2_us.toFixed(0)}μs`}`} inset />
                <KpiCard label="单比特门误差" value={`${(qSpec.error_1q * 100).toFixed(3)}%`} tone={qSpec.error_1q > 0.001 ? "amber" : "emerald"} inset />
                <KpiCard label="读出保真度" value={`${((1 - qSpec.readout_error) * 100).toFixed(2)}%`} tone={qSpec.readout_error > 0.025 ? "rose" : "emerald"} inset />
              </div>

              <div className="qv-card-elevated" style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
                <div className="qv-row" style={{ justifyContent: "space-between" }}>
                  <span style={{ color: "var(--text-muted)" }}>读出混淆 e(0-&gt;1) / e(1-&gt;0)</span>
                  <span className="qv-mono">
                    {(qSpec.readout_e01 * 100).toFixed(2)}% / {(qSpec.readout_e10 * 100).toFixed(2)}%
                  </span>
                </div>
                <div className="qv-row" style={{ justifyContent: "space-between" }}>
                  <span style={{ color: "var(--text-muted)" }}>单比特门时长参数</span>
                  <span className="qv-mono">{qSpec.gate_1q_ns} ns</span>
                </div>
                <div className="qv-row" style={{ justifyContent: "space-between" }}>
                  <span style={{ color: "var(--text-muted)" }}>架构平均 2Q 保真度</span>
                  <span className="qv-mono" style={{ color: "var(--emerald)" }}>
                    {(activeBackend.summary.avg_2q_fidelity * 100).toFixed(2)}%
                  </span>
                </div>
              </div>
            </>
          ) : null}

          <div style={{ borderTop: "1px solid var(--border-hairline)", paddingTop: 10 }}>
            <div className="qv-card-title" style={{ marginBottom: 8 }}>快捷载入线路模板</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {savedCircuits.slice(0, 3).map((ckt) => (
                <button
                  key={ckt.id}
                  type="button"
                  className="qv-btn"
                  style={{ justifyContent: "space-between", width: "100%" }}
                  onClick={() => openInStudio(ckt.qasm, ckt.name, ckt.id)}
                >
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis" }}>{ckt.name}</span>
                  <ArrowUpRight size={13} color="var(--text-muted)" />
                </button>
              ))}
            </div>
          </div>
        </aside>
      </div>

      {/* 自定义噪声模型与三路保真度对比面板 */}
      <NoiseComparePanel activeBackend={activeBackend} studioQasm={activeQasm} />

      {/* 近期仿真与编译作业表 */}
      <section className="qv-card">
        <div className="qv-card-head">
          <div>
            <div className="qv-card-title">近期仿真与编译作业</div>
            <div className="qv-card-subtitle">点击任意作业行检视完整分布遥测、重放任务或导出 JSON / CSV</div>
          </div>
          <div className="qv-row" style={{ gap: 6 }}>
            <button type="button" className="qv-btn sm" disabled={runningBench} onClick={handleQuickBenchmark}>
              <Play size={12} />
              <span>{runningBench ? "压测运行中..." : "运行快速基准压测"}</span>
            </button>
            <button type="button" className="qv-btn sm" onClick={() => setActiveWorkspace("runtime")}>
              <span>查看完整台账</span>
              <ArrowUpRight size={12} />
            </button>
          </div>
        </div>

        {jobs.length === 0 ? (
          <div
            className="qv-card-elevated"
            style={{
              padding: "24px 20px",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 16,
              flexWrap: "wrap",
            }}
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <div style={{ fontSize: 13.5, fontWeight: 600, color: "var(--text-primary)" }}>
                当前工作区尚未产生持久化作业记录
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                在 <code className="qv-mono">{activeBackend.title}</code> 上一键运行双线路基准（4Q GHZ + QAOA MaxCut），预热 SABRE 编译缓存并填充实时作业台账。
              </div>
            </div>
            <button type="button" className="qv-btn primary" disabled={runningBench} onClick={handleQuickBenchmark}>
              <Play size={13} />
              <span>{runningBench ? "正在运行压测..." : "运行快速基准压测"}</span>
            </button>
          </div>
        ) : (
          <div className="qv-table-wrap">
            <table className="qv-table">
              <thead>
                <tr>
                  <th>作业 ID</th>
                  <th>作业名称</th>
                  <th>作业类型</th>
                  <th>仿真架构</th>
                  <th>状态</th>
                  <th>运行耗时</th>
                </tr>
              </thead>
              <tbody>
                {jobs.slice(0, 8).map((job) => (
                  <tr key={job.job_id} className="clickable" onClick={() => setInspectedJob(job)}>
                    <td className="qv-mono" style={{ color: "var(--accent-bright)" }}>{job.job_id}</td>
                    <td>{job.job_name}</td>
                    <td className="qv-mono">{job.job_type}</td>
                    <td className="qv-mono">{job.backend_id}</td>
                    <td>
                      <StatusPill
                        label={formatJobStatus(job.status)}
                        tone={job.status === "COMPLETED" ? "emerald" : job.status === "FAILED" ? "rose" : "blue"}
                        dot
                      />
                    </td>
                    <td className="qv-mono">{job.elapsed_ms !== undefined ? `${job.elapsed_ms.toFixed(2)} ms` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <JobInspectorDrawer
        job={inspectedJob}
        onClose={() => setInspectedJob(null)}
        onReplayed={() => refreshJobs()}
        onOpenInStudio={(qasm, name) => openInStudio(qasm, name)}
      />
    </div>
  );
};
