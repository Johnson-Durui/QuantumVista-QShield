import React, { useState } from "react";
import { Activity, Cpu, Layers, Play } from "lucide-react";
import {
  CircuitSnapshot,
  NoiseCompareResponse,
  QpuBackendProfile,
  ThemeMode,
  TranspilerInspectResponse,
} from "../../types/cloud";
import { CopyButton, KpiCard, StatusPill } from "../../components/ui/Primitives";
import { QpuTopologySvg } from "../../components/charts/QpuTopologySvg";
import {
  BarHistogramSvg,
  BlochSphereCanvas,
  GroupedBarComparisonSvg,
  MultiLinePlotSvg,
} from "../../components/charts/ScientificSvgCharts";

export interface StudioNoiseParams {
  t1_us: number;
  t2_us: number;
  gate_1q_pct: number;
  gate_2q_pct: number;
  readout_pct: number;
  enable_zne: boolean;
}

interface Props {
  backend: QpuBackendProfile;
  theme: ThemeMode;
  inspectData: TranspilerInspectResponse | null;
  snapshot: CircuitSnapshot;
  noiseParams: StudioNoiseParams;
  onChangeNoiseParams: (next: StudioNoiseParams) => void;
  noiseResult: NoiseCompareResponse | null;
  noiseError: string;
  runningNoise: boolean;
  onRunNoiseCompare: (override?: StudioNoiseParams) => void;
  activeTab: "transpiler" | "statevector" | "noise";
  onChangeTab: (tab: "transpiler" | "statevector" | "noise") => void;
}

function shortPassLabel(passName: string): string {
  const n = passName.toLowerCase();
  if (n.includes("zx")) return "ZX-Opt";
  if (n.includes("peephole")) return "Peephole";
  if (n.includes("post-route") || n.includes("post_route") || n.includes("post route")) return "Post-Opt";
  if (n.includes("layout") || n.includes("noise")) return "Layout";
  if (n.includes("sabre") || n.includes("rout")) return "SABRE";
  if (n.includes("su(2)") || n.includes("euler") || n.includes("fusion") || n.includes("1q") || n.includes("basis") || n.includes("unroll")) return "SU(2)";
  if (n.includes("dd") || n.includes("xy4") || n.includes("decoupl") || n.includes("sched") || n.includes("pulse") || n.includes("virtual")) return "XY4-DD";
  if (n.includes("cancel") || n.includes("commut")) return "Cancel";
  return passName.split(/[\s\-_/]/)[0].slice(0, 8);
}

function localizePassName(passName: string): string {
  const n = passName.toLowerCase();
  if (n.includes("zx")) return "ZX-Calculus 图形重写";
  if (n.includes("peephole")) return "窥孔逆门消去与旋转融合";
  if (n.includes("layout") || n.includes("noise")) return "噪声感知拓扑子图映射";
  if (n.includes("sabre")) return "SABRE 拓扑 SWAP 路由";
  if (n.includes("post-route") || n.includes("post_route")) return "路由后冗余门消去";
  if (n.includes("su(2)") || n.includes("euler") || n.includes("basis") || n.includes("unroll") || n.includes("1q")) return "单比特 SU(2) 融合与虚拟 Z";
  if (n.includes("dd") || n.includes("xy4") || n.includes("sched") || n.includes("pulse")) return "XY4 动态解耦与时序调度";
  return passName;
}

export const TranspilerInspector: React.FC<Props> = ({
  backend,
  theme,
  inspectData,
  snapshot,
  noiseParams,
  onChangeNoiseParams,
  noiseResult,
  noiseError,
  runningNoise,
  onRunNoiseCompare,
  activeTab,
  onChangeTab,
}) => {
  const [blochQubit, setBlochQubit] = useState(0);
  const [selectedPhysQ, setSelectedPhysQ] = useState<number | null>(null);

  const topBasis = [...snapshot.basis]
    .filter((b) => b.prob > 0.001)
    .sort((a, b) => b.prob - a.prob)
    .slice(0, 12);

  const activeBloch = snapshot.bloch[blochQubit] ?? snapshot.bloch[0];

  return (
    <section className="qv-card" style={{ height: "100%" }}>
      <div className="qv-card-head">
        <div className="qv-tabs">
          <button
            type="button"
            className={`qv-tab ${activeTab === "transpiler" ? "active" : ""}`}
            onClick={() => onChangeTab("transpiler")}
          >
            <Layers size={12} />
            <span>编译管线对比</span>
          </button>
          <button
            type="button"
            className={`qv-tab ${activeTab === "statevector" ? "active" : ""}`}
            onClick={() => onChangeTab("statevector")}
          >
            <Cpu size={12} />
            <span>态矢预览</span>
          </button>
          <button
            type="button"
            className={`qv-tab ${activeTab === "noise" ? "active" : ""}`}
            onClick={() => onChangeTab("noise")}
          >
            <Activity size={12} />
            <span>噪声与 ZNE 对比</span>
          </button>
        </div>
      </div>

      {/* Tab 1: 编译管线对比 */}
      {activeTab === "transpiler" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {!inspectData ? (
            <div style={{ padding: "24px 0", textAlign: "center", color: "var(--text-muted)" }}>
              点击「编译并检视」以评估 SABRE 拓扑路由、ZX-Calculus 优化及拓扑比特映射。
            </div>
          ) : (
            <>
              <div className="qv-kpi-grid-3">
                <KpiCard
                  label="深度 (编译前 -> 后)"
                  value={`${inspectData.original.depth} -> ${inspectData.compiled.depth}`}
                  sub={`O${inspectData.opt_level} ${inspectData.enable_zx ? "+ ZX-Opt" : ""}`}
                  inset
                />
                <KpiCard
                  label="双比特门 / SWAP"
                  value={`${inspectData.compiled.two_qubit_gates} / ${inspectData.inserted_swaps}`}
                  sub={`原始 2Q: ${inspectData.original.two_qubit_gates}`}
                  inset
                />
                <KpiCard
                  label="预估线路保真度"
                  value={`${(inspectData.estimated_fidelity * 100).toFixed(2)}%`}
                  sub={`T 门 ${inspectData.original.t_count} -> ${inspectData.compiled.t_count}`}
                  tone={inspectData.estimated_fidelity >= 0.85 ? "emerald" : "amber"}
                  inset
                />
              </div>

              {inspectData.pass_breakdown.length > 0 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <div className="qv-card-title">逐阶段编译优化拆解</div>
                  <BarHistogramSvg
                    data={inspectData.pass_breakdown.map((p) => ({
                      label: shortPassLabel(p.pass_name),
                      value: p.gates_after,
                      color: "var(--accent)",
                    }))}
                    height={145}
                    valueFormatter={(v) => `${Math.round(v)}门`}
                  />
                  <div className="qv-table-wrap">
                    <table className="qv-table">
                      <thead>
                        <tr>
                          <th>优化 Pass 阶段</th>
                          <th>门数变化</th>
                          <th>深度变化</th>
                          <th>2Q 门</th>
                        </tr>
                      </thead>
                      <tbody>
                        {inspectData.pass_breakdown.map((p, idx) => (
                          <tr key={idx}>
                            <td>{localizePassName(p.pass_name)}</td>
                            <td className="qv-mono">{p.gates_before} -&gt; {p.gates_after}</td>
                            <td className="qv-mono">{p.depth_before} -&gt; {p.depth_after}</td>
                            <td className="qv-mono">{p.two_qubit_after}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div className="qv-row" style={{ justifyContent: "space-between" }}>
                  <span className="qv-card-title">目标拓扑比特映射叠加</span>
                  <span className="qv-mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                    映射: [{inspectData.initial_layout.join(", ")}] · Virtual-Z: {inspectData.virtual_z_gates}
                  </span>
                </div>
                <QpuTopologySvg
                  backend={backend}
                  metric="t1"
                  selectedQubit={selectedPhysQ}
                  activeLayout={inspectData.initial_layout}
                  onSelectQubit={setSelectedPhysQ}
                  height={210}
                />
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div className="qv-row" style={{ justifyContent: "space-between" }}>
                  <span className="qv-card-title">编译后 OpenQASM</span>
                  <CopyButton text={inspectData.compiled_qasm} label="复制 QASM" />
                </div>
                <pre className="qv-code-block" style={{ maxHeight: 150, overflowY: "auto" }}>
                  {inspectData.compiled_qasm}
                </pre>
              </div>
            </>
          )}
        </div>
      )}

      {/* Tab 2: 态矢预览 */}
      {activeTab === "statevector" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="qv-card-title">态矢测量概率分布</div>
          <BarHistogramSvg
            data={topBasis.map((b) => ({
              label: `|${b.bitstring}>`,
              value: b.prob,
              color: "var(--accent)",
            }))}
            height={185}
          />

          <div className="qv-row" style={{ justifyContent: "space-between" }}>
            <span className="qv-card-title">单比特约化布洛赫球检视</span>
            <div className="qv-row" style={{ gap: 4 }}>
              {snapshot.bloch.map((b) => (
                <button
                  key={b.qubit}
                  type="button"
                  className={`qv-btn sm ${blochQubit === b.qubit ? "primary" : ""}`}
                  onClick={() => setBlochQubit(b.qubit)}
                >
                  q[{b.qubit}]
                </button>
              ))}
            </div>
          </div>

          {activeBloch && (
            <div className="qv-grid-2" style={{ gap: 10 }}>
              <BlochSphereCanvas
                x={activeBloch.x}
                y={activeBloch.y}
                z={activeBloch.z}
                purity={activeBloch.purity}
                label={`q[${activeBloch.qubit}]`}
                theme={theme}
                height={195}
              />
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <KpiCard label="基态概率 P(|0>) / P(|1>)" value={`${(activeBloch.p0 * 100).toFixed(1)}% / ${(activeBloch.p1 * 100).toFixed(1)}%`} inset />
                <KpiCard label="约化纯度 Tr(rho^2)" value={activeBloch.purity.toFixed(4)} tone={activeBloch.purity < 0.75 ? "blue" : "emerald"} inset />
                <KpiCard label="非零计算基态数" value={topBasis.length} inset />
              </div>
            </div>
          )}
        </div>
      )}

      {/* Tab 3: 实时编辑线路噪声与 ZNE 三路对比 */}
      {activeTab === "noise" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="qv-card-elevated" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div className="qv-row" style={{ justifyContent: "space-between" }}>
              <span className="qv-card-title">当前编辑线路噪声参数</span>
              <div className="qv-row" style={{ gap: 8 }}>
                <label className="qv-row" style={{ fontSize: 11.5, gap: 4, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={noiseParams.enable_zne}
                    onChange={(e) => onChangeNoiseParams({ ...noiseParams, enable_zne: e.target.checked })}
                  />
                  <span>ZNE 缓解</span>
                </label>
                <button
                  type="button"
                  className="qv-btn sm primary"
                  disabled={runningNoise}
                  onClick={() => onRunNoiseCompare()}
                >
                  <Play size={11} />
                  <span>{runningNoise ? "仿真中..." : "在当前线路上运行对比"}</span>
                </button>
              </div>
            </div>

            <div className="qv-kpi-grid-3">
              <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11, color: "var(--text-secondary)" }}>
                <div className="qv-row" style={{ justifyContent: "space-between" }}>
                  <span>T1 / T2 (μs)</span>
                  <span className="qv-mono">{noiseParams.t1_us} / {noiseParams.t2_us}</span>
                </div>
                <input
                  type="range"
                  min={20}
                  max={250}
                  step={5}
                  value={noiseParams.t1_us}
                  onChange={(e) => {
                    const nextT1 = Number(e.target.value);
                    onChangeNoiseParams({ ...noiseParams, t1_us: nextT1, t2_us: Math.min(noiseParams.t2_us, nextT1) });
                  }}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11, color: "var(--text-secondary)" }}>
                <div className="qv-row" style={{ justifyContent: "space-between" }}>
                  <span>2Q 门误差</span>
                  <span className="qv-mono">{noiseParams.gate_2q_pct.toFixed(2)}%</span>
                </div>
                <input
                  type="range"
                  min={0.2}
                  max={6.0}
                  step={0.1}
                  value={noiseParams.gate_2q_pct}
                  onChange={(e) => onChangeNoiseParams({ ...noiseParams, gate_2q_pct: Number(e.target.value) })}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11, color: "var(--text-secondary)" }}>
                <div className="qv-row" style={{ justifyContent: "space-between" }}>
                  <span>读出误差</span>
                  <span className="qv-mono">{noiseParams.readout_pct.toFixed(2)}%</span>
                </div>
                <input
                  type="range"
                  min={0.2}
                  max={6.0}
                  step={0.1}
                  value={noiseParams.readout_pct}
                  onChange={(e) => onChangeNoiseParams({ ...noiseParams, readout_pct: Number(e.target.value) })}
                />
              </label>
            </div>
          </div>

          {noiseError && (
            <div className="qv-card-elevated" style={{ borderColor: "rgba(239,68,68,0.4)", color: "var(--rose)", fontSize: 12 }}>
              {noiseError}
            </div>
          )}

          {!noiseResult ? (
            <div style={{ padding: "22px 10px", textAlign: "center", color: "var(--text-muted)" }}>
              点击「在当前线路上运行对比」或工具栏「噪声与 ZNE 对比」，对左侧实时编辑的线路运行理想态矢、含噪 Kraus 密度矩阵与 ZNE 外推三路对比（支持 1-8 量子比特）。
            </div>
          ) : (
            <>
              <div className="qv-row" style={{ justifyContent: "space-between" }}>
                <div className="qv-row" style={{ gap: 6 }}>
                  <StatusPill label={`${noiseResult.num_qubits}Q · ${noiseResult.num_gates} 门`} tone="blue" />
                  <StatusPill
                    label={`ZNE 误差压制 ${noiseResult.metrics.zne_error_reduction_factor.toFixed(2)}x`}
                    tone="emerald"
                    dot
                  />
                </div>
                <span className="qv-mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                  耗时 {noiseResult.elapsed_ms.toFixed(2)} ms
                </span>
              </div>

              <div className="qv-kpi-grid-3">
                <KpiCard
                  label="含噪保真度"
                  value={`${(noiseResult.metrics.noisy_hellinger_fidelity * 100).toFixed(2)}%`}
                  sub={`TVD ${noiseResult.metrics.noisy_tvd.toFixed(4)}`}
                  tone={noiseResult.metrics.noisy_hellinger_fidelity >= 0.88 ? "amber" : "rose"}
                  inset
                />
                <KpiCard
                  label="ZNE 缓解保真度"
                  value={`${(noiseResult.metrics.zne_hellinger_fidelity * 100).toFixed(2)}%`}
                  sub={`TVD ${noiseResult.metrics.zne_tvd.toFixed(4)}`}
                  tone="emerald"
                  inset
                />
                <KpiCard
                  label="保真度增益 / 纯度"
                  value={`+${((noiseResult.metrics.zne_hellinger_fidelity - noiseResult.metrics.noisy_hellinger_fidelity) * 100).toFixed(2)}%`}
                  sub={`Tr(rho^2)=${noiseResult.metrics.noisy_purity.toFixed(3)}`}
                  tone="blue"
                  inset
                />
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div className="qv-card-title">理想 vs 含噪 vs ZNE 概率分布叠加</div>
                <GroupedBarComparisonSvg bars={noiseResult.comparison_bars} height={185} />
              </div>

              {noiseResult.fold_curve.length > 1 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <div className="qv-card-title">幺正折叠噪声外推轨迹 (1x / 3x / 5x)</div>
                  <MultiLinePlotSvg
                    xs={noiseResult.fold_curve.map((pt) => pt.scale_factor)}
                    series={[
                      { label: "态保真度 F", values: noiseResult.fold_curve.map((pt) => pt.state_fidelity), color: "var(--accent-bright)" },
                      { label: "奇偶期望 <Z>", values: noiseResult.fold_curve.map((pt) => pt.parity_expectation), color: "var(--emerald)" },
                    ]}
                    xLabel="门折叠倍率 (λ)"
                    height={165}
                  />
                </div>
              )}
            </>
          )}
        </div>
      )}
    </section>
  );
};
