import React, { useState } from "react";
import { Play, Plus, Trash2 } from "lucide-react";
import { useWorkspace } from "../../store/WorkspaceContext";
import { BatchPubInput, BatchRuntimeResponse } from "../../types/cloud";
import { executeBatchPrimitives } from "../../engine/apiClient";
import { KpiCard, StatusPill } from "../../components/ui/Primitives";
import { BarHistogramSvg, WaterfallGanttSvg } from "../../components/charts/ScientificSvgCharts";

const DEFAULT_PUBS: BatchPubInput[] = [
  {
    pub_id: "pub_bell_sampler",
    primitive: "sampler",
    qasm: `OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0], q[1];`,
    shots: 1024,
    observablesText: "ZZ, XX",
    executionMode: "auto",
  },
  {
    pub_id: "pub_bell_cached_est",
    primitive: "estimator",
    qasm: `OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0], q[1];`,
    shots: 1024,
    observablesText: "ZZ, XX, YY",
    executionMode: "statevector",
  },
  {
    pub_id: "pub_noisy_ghz3",
    primitive: "sampler",
    qasm: `OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[3];\nh q[0];\ncx q[0], q[1];\ncx q[1], q[2];`,
    shots: 1024,
    observablesText: "ZZZ",
    executionMode: "density_matrix",
  },
];

export const BatchPubWorkbench: React.FC = () => {
  const { activeBackendId } = useWorkspace();
  const [pubs, setPubs] = useState<BatchPubInput[]>(DEFAULT_PUBS);
  const [optLevel, setOptLevel] = useState(3);
  const [running, setRunning] = useState(false);
  const [batchRes, setBatchRes] = useState<BatchRuntimeResponse | null>(null);
  const [selectedPubIdx, setSelectedPubIdx] = useState(0);

  const addPub = () => {
    const nextIdx = pubs.length + 1;
    setPubs((prev) => [
      ...prev,
      {
        pub_id: `pub_custom_${nextIdx}`,
        primitive: "sampler",
        qasm: `OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\nry(pi/3) q[1];\ncx q[0], q[1];`,
        shots: 1024,
        observablesText: "ZZ, ZI",
        executionMode: "auto",
      },
    ]);
  };

  const updatePub = (idx: number, patch: Partial<BatchPubInput>) => {
    setPubs((prev) => prev.map((p, i) => (i === idx ? { ...p, ...patch } : p)));
  };

  const removePub = (idx: number) => {
    if (pubs.length <= 1) return;
    setPubs((prev) => prev.filter((_, i) => i !== idx));
    setSelectedPubIdx(0);
  };

  const handleExecute = async () => {
    setRunning(true);
    try {
      const res = await executeBatchPrimitives({
        pubs,
        backend_id: activeBackendId,
        opt_level: optLevel,
      });
      setBatchRes(res);
      setSelectedPubIdx(0);
    } finally {
      setRunning(false);
    }
  };

  const activeResult = batchRes?.results[selectedPubIdx] ?? batchRes?.results[0] ?? null;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="qv-grid-main-side">
        {/* 批处理 PUB 队列 */}
        <section className="qv-card">
          <div className="qv-card-head">
            <div>
              <div className="qv-card-title">批处理 PUB 队列 (Primitive Unified Blocs)</div>
              <div className="qv-card-subtitle">
                相同线路自动共享 SHA-256 编译缓存；C++20 异构调度自动路由至稳定子 / 态矢 / Kraus 密度矩阵引擎
              </div>
            </div>
            <div className="qv-row">
              <select
                className="qv-select qv-mono"
                style={{ height: 28, fontSize: 11.5 }}
                value={optLevel}
                onChange={(e) => setOptLevel(Number(e.target.value))}
                aria-label="批处理优化等级"
              >
                {[0, 1, 2, 3].map((o) => (
                  <option key={o} value={o}>
                    优化 O{o}
                  </option>
                ))}
              </select>
              <button type="button" className="qv-btn sm" onClick={addPub}>
                <Plus size={12} />
                <span>新增 PUB</span>
              </button>
              <button type="button" className="qv-btn sm primary" disabled={running} onClick={handleExecute}>
                <Play size={12} />
                <span>{running ? "执行中..." : `执行批处理 (${pubs.length})`}</span>
              </button>
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {pubs.map((pub, idx) => (
              <div key={idx} className="qv-card-elevated" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div className="qv-row" style={{ justifyContent: "space-between" }}>
                  <div className="qv-row" style={{ gap: 6 }}>
                    <input
                      className="qv-input qv-mono"
                      style={{ width: 165, height: 26, fontSize: 11.5 }}
                      value={pub.pub_id}
                      onChange={(e) => updatePub(idx, { pub_id: e.target.value })}
                      aria-label="PUB 标识"
                    />
                    <select
                      className="qv-select"
                      style={{ height: 26, fontSize: 11.5 }}
                      value={pub.primitive}
                      onChange={(e) => updatePub(idx, { primitive: e.target.value as BatchPubInput["primitive"] })}
                      aria-label="原语类型"
                    >
                      <option value="sampler">Sampler 采样</option>
                      <option value="estimator">Estimator 期望</option>
                    </select>
                    <select
                      className="qv-select qv-mono"
                      style={{ height: 26, fontSize: 11.5 }}
                      value={pub.executionMode}
                      onChange={(e) => updatePub(idx, { executionMode: e.target.value as BatchPubInput["executionMode"] })}
                      aria-label="执行引擎模式"
                    >
                      <option value="auto">auto 自动路由</option>
                      <option value="stabilizer">stabilizer 稳定子</option>
                      <option value="statevector">statevector 态矢</option>
                      <option value="density_matrix">density_matrix 含噪DM</option>
                    </select>
                    <input
                      type="number"
                      className="qv-input qv-mono"
                      style={{ width: 76, height: 26, fontSize: 11.5 }}
                      value={pub.shots}
                      min={64}
                      max={16384}
                      step={256}
                      onChange={(e) => updatePub(idx, { shots: Number(e.target.value) })}
                      title="采样次数 Shots"
                    />
                  </div>
                  <button
                    type="button"
                    className="qv-btn sm ghost"
                    disabled={pubs.length <= 1}
                    onClick={() => removePub(idx)}
                    title="移除该 PUB"
                  >
                    <Trash2 size={12} />
                  </button>
                </div>

                {pub.primitive === "estimator" && (
                  <label className="qv-row" style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                    <span>泡利可观测量 (逗号分隔):</span>
                    <input
                      className="qv-input qv-mono"
                      style={{ flex: 1, height: 26, fontSize: 11.5 }}
                      value={pub.observablesText}
                      onChange={(e) => updatePub(idx, { observablesText: e.target.value })}
                    />
                  </label>
                )}

                <textarea
                  className="qv-textarea"
                  rows={5}
                  style={{ minHeight: 96, fontSize: 12, lineHeight: 1.5 }}
                  value={pub.qasm}
                  onChange={(e) => updatePub(idx, { qasm: e.target.value })}
                  spellCheck={false}
                />
              </div>
            ))}
          </div>
        </section>

        {/* 执行追踪瀑布流与结果 */}
        <aside className="qv-card">
          <div className="qv-card-head">
            <div>
              <div className="qv-card-title">执行追踪瀑布流与结果</div>
              <div className="qv-card-subtitle">微秒级解析 / SABRE 编译 / C++20 执行阶段耗时拆解</div>
            </div>
            {batchRes && <StatusPill label={`${batchRes.total_batch_ms.toFixed(2)} ms`} tone="emerald" />}
          </div>

          {!batchRes ? (
            <div style={{ padding: "36px 12px", textAlign: "center", color: "var(--text-muted)" }}>
              点击「执行批处理」提交 PUB 队列至 Runtime V2，实时查看执行瀑布流、SHA-256 缓存命中与采样/期望结果。
            </div>
          ) : (
            <>
              <div className="qv-kpi-grid-3">
                <KpiCard label="批处理 PUB 数" value={batchRes.total_pubs} inset />
                <KpiCard
                  label="编译缓存命中"
                  value={`${batchRes.compile_cache_hits} (${(batchRes.compile_cache_hit_ratio * 100).toFixed(0)}%)`}
                  tone={batchRes.compile_cache_hits > 0 ? "emerald" : "default"}
                  inset
                />
                <KpiCard label="批处理总耗时" value={`${batchRes.total_batch_ms.toFixed(2)} ms`} tone="blue" inset />
              </div>

              <WaterfallGanttSvg results={batchRes.results} />

              <div className="qv-row" style={{ gap: 5 }}>
                {batchRes.results.map((r, i) => (
                  <button
                    key={r.pub_id}
                    type="button"
                    className={`qv-btn sm ${i === selectedPubIdx ? "primary" : ""}`}
                    onClick={() => setSelectedPubIdx(i)}
                  >
                    <span className="qv-mono">{r.pub_id}</span>
                    {r.compile_cache_hit && <span style={{ fontSize: 9.5, opacity: 0.9 }}>命中</span>}
                  </button>
                ))}
              </div>

              {activeResult && (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div className="qv-row" style={{ gap: 6 }}>
                    <StatusPill label={activeResult.primitive === "sampler" ? "SAMPLER 采样" : "ESTIMATOR 期望"} tone="blue" />
                    <StatusPill label={activeResult.routed_engine} tone="emerald" />
                    <StatusPill
                      label={activeResult.compile_cache_hit ? `缓存命中 (${activeResult.compilation.cache_key})` : `新编译 (${activeResult.compilation.cache_key})`}
                      tone={activeResult.compile_cache_hit ? "emerald" : "default"}
                    />
                  </div>

                  {activeResult.counts && (
                    <BarHistogramSvg
                      data={Object.entries(activeResult.counts)
                        .sort((a, b) => b[1] - a[1])
                        .slice(0, 10)
                        .map(([k, v]) => ({ label: k.startsWith("|") ? k : `|${k}>`, value: v }))}
                      height={165}
                    />
                  )}

                  {activeResult.observable_terms && (
                    <div className="qv-table-wrap">
                      <table className="qv-table">
                        <thead>
                          <tr>
                            <th>泡利可观测量</th>
                            <th>权重系数</th>
                            <th>期望值 &lt;P&gt;</th>
                          </tr>
                        </thead>
                        <tbody>
                          {activeResult.observable_terms.map((t, idx) => (
                            <tr key={idx}>
                              <td className="qv-mono">{t.pauli}</td>
                              <td className="qv-mono">{t.coeff.toFixed(2)}</td>
                              <td className="qv-mono" style={{ color: "var(--emerald)", fontWeight: 600 }}>
                                {t.expectation.toFixed(6)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {activeResult.noisy_telemetry && (
                    <div className="qv-kpi-grid-3">
                      <KpiCard label="含噪态保真度" value={activeResult.noisy_telemetry.state_fidelity_vs_ideal.toFixed(4)} tone="emerald" inset />
                      <KpiCard label="密度矩阵纯度" value={activeResult.noisy_telemetry.purity.toFixed(4)} inset />
                      <KpiCard label="矩阵迹 Tr(rho)" value={activeResult.noisy_telemetry.trace.toFixed(6)} inset />
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </aside>
      </div>
    </div>
  );
};
