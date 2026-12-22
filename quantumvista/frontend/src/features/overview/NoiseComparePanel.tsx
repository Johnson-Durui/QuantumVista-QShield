import React, { useEffect, useState } from "react";
import { Activity, Play, SlidersHorizontal } from "lucide-react";
import { NoiseCompareResponse, QpuBackendProfile } from "../../types/cloud";
import { compareNoiseSimulation } from "../../engine/apiClient";
import { KpiCard, StatusPill } from "../../components/ui/Primitives";
import { GroupedBarComparisonSvg, MultiLinePlotSvg } from "../../components/charts/ScientificSvgCharts";

interface Props {
  activeBackend: QpuBackendProfile;
  studioQasm: string;
}

const NOISE_PRESET_CIRCUITS: Array<{ id: string; label: string; qasm: string }> = [
  {
    id: "ghz4",
    label: "4Q GHZ 纠缠基准",
    qasm: `OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\nh q[0];\ncx q[0], q[1];\ncx q[1], q[2];\ncx q[2], q[3];`,
  },
  {
    id: "bell3t",
    label: "3Q 非克利福德相位",
    qasm: `OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[3];\nh q[0];\nt q[0];\ncx q[0], q[1];\nry(pi/3) q[2];\ncx q[1], q[2];`,
  },
  {
    id: "studio",
    label: "使用当前 IDE 线路",
    qasm: "",
  },
];

export const NoiseComparePanel: React.FC<Props> = ({ activeBackend, studioQasm }) => {
  const [presetId, setPresetId] = useState<string>("ghz4");
  const [t1Us, setT1Us] = useState<number>(Math.min(300, Math.round(activeBackend.summary.avg_t1_us)));
  const [t2Us, setT2Us] = useState<number>(Math.min(200, Math.round(activeBackend.summary.avg_t2_us)));
  const [gate1qPct, setGate1qPct] = useState<number>(+((1 - activeBackend.summary.avg_1q_fidelity) * 100).toFixed(2));
  const [gate2qPct, setGate2qPct] = useState<number>(+((1 - activeBackend.summary.avg_2q_fidelity) * 100).toFixed(2));
  const [readoutPct, setReadoutPct] = useState<number>(+(activeBackend.summary.avg_readout_error * 100).toFixed(2));
  const [enableZne, setEnableZne] = useState<boolean>(true);

  const [running, setRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [result, setResult] = useState<NoiseCompareResponse | null>(null);

  useEffect(() => {
    setT1Us(Math.min(300, Math.max(20, Math.round(activeBackend.summary.avg_t1_us))));
    setT2Us(Math.min(200, Math.max(15, Math.round(activeBackend.summary.avg_t2_us))));
    setGate1qPct(Math.max(0.02, Math.min(2.0, +((1 - activeBackend.summary.avg_1q_fidelity) * 100).toFixed(2))));
    setGate2qPct(Math.max(0.2, Math.min(6.0, +((1 - activeBackend.summary.avg_2q_fidelity) * 100).toFixed(2))));
    setReadoutPct(Math.max(0.2, Math.min(6.0, +(activeBackend.summary.avg_readout_error * 100).toFixed(2))));
  }, [activeBackend.backend_id]);

  const activeQasm =
    presetId === "studio"
      ? studioQasm
      : NOISE_PRESET_CIRCUITS.find((p) => p.id === presetId)?.qasm ?? NOISE_PRESET_CIRCUITS[0].qasm;

  const handleRunCompare = async () => {
    setRunning(true);
    setErrorMsg("");
    try {
      const res = await compareNoiseSimulation({
        qasm: activeQasm,
        shots: 1024,
        t1_us: t1Us,
        t2_us: t2Us,
        gate_1q_error: +(gate1qPct / 100).toFixed(5),
        gate_2q_error: +(gate2qPct / 100).toFixed(5),
        readout_error: +(readoutPct / 100).toFixed(5),
        enable_zne: enableZne,
      });
      setResult(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "三路含噪仿真执行失败");
    } finally {
      setRunning(false);
    }
  };

  useEffect(() => {
    handleRunCompare();
  }, []);

  const m = result?.metrics;

  return (
    <section className="qv-card">
      <div className="qv-card-head">
        <div>
          <div className="qv-card-title">
            <SlidersHorizontal size={14} color="var(--accent-bright)" />
            <span>自定义噪声模型与三路保真度对比</span>
            <StatusPill label="理想态矢 vs 含噪 Kraus vs ZNE 外推" tone="blue" />
          </div>
          <div className="qv-card-subtitle">
            在纯软件 C++20 精确 Kraus 密度矩阵引擎上自由调节相干寿命与门误差参数，量化零噪声外推（ZNE）误差压制收益
          </div>
        </div>

        <div className="qv-row" style={{ gap: 8 }}>
          <select
            aria-label="三路对比测试线路"
            className="qv-select"
            value={presetId}
            onChange={(e) => setPresetId(e.target.value)}
          >
            {NOISE_PRESET_CIRCUITS.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>

          <label className="qv-row" style={{ fontSize: 12, gap: 5, cursor: "pointer" }}>
            <input type="checkbox" checked={enableZne} onChange={(e) => setEnableZne(e.target.checked)} />
            <span>启用 ZNE</span>
          </label>

          <button type="button" className="qv-btn primary" disabled={running} onClick={handleRunCompare}>
            <Play size={13} />
            <span>{running ? "三路仿真计算中..." : "运行理想 vs 含噪 vs ZNE 对比"}</span>
          </button>
        </div>
      </div>

      {/* 5 列可调噪声模型参数滑块 */}
      <div className="qv-kpi-strip">
        <label className="qv-kpi inset" style={{ gap: 6 }}>
          <div className="qv-kpi-label">
            <span>能量弛豫 T1</span>
            <span className="qv-mono" style={{ color: "var(--text-primary)" }}>{t1Us} μs</span>
          </div>
          <input type="range" min={20} max={300} step={5} value={t1Us} onChange={(e) => setT1Us(Number(e.target.value))} />
        </label>

        <label className="qv-kpi inset" style={{ gap: 6 }}>
          <div className="qv-kpi-label">
            <span>退相干时间 T2</span>
            <span className="qv-mono" style={{ color: "var(--text-primary)" }}>{t2Us} μs</span>
          </div>
          <input type="range" min={10} max={200} step={5} value={t2Us} onChange={(e) => setT2Us(Number(e.target.value))} />
        </label>

        <label className="qv-kpi inset" style={{ gap: 6 }}>
          <div className="qv-kpi-label">
            <span>单比特门误差</span>
            <span className="qv-mono" style={{ color: "var(--text-primary)" }}>{gate1qPct.toFixed(2)}%</span>
          </div>
          <input type="range" min={0.02} max={2.0} step={0.02} value={gate1qPct} onChange={(e) => setGate1qPct(Number(e.target.value))} />
        </label>

        <label className="qv-kpi inset" style={{ gap: 6 }}>
          <div className="qv-kpi-label">
            <span>双比特门误差</span>
            <span className="qv-mono" style={{ color: "var(--text-primary)" }}>{gate2qPct.toFixed(2)}%</span>
          </div>
          <input type="range" min={0.2} max={6.0} step={0.1} value={gate2qPct} onChange={(e) => setGate2qPct(Number(e.target.value))} />
        </label>

        <label className="qv-kpi inset" style={{ gap: 6 }}>
          <div className="qv-kpi-label">
            <span>测量读出误差</span>
            <span className="qv-mono" style={{ color: "var(--text-primary)" }}>{readoutPct.toFixed(2)}%</span>
          </div>
          <input type="range" min={0.2} max={6.0} step={0.1} value={readoutPct} onChange={(e) => setReadoutPct(Number(e.target.value))} />
        </label>
      </div>

      {errorMsg && (
        <div className="qv-card-elevated" style={{ borderColor: "rgba(239,68,68,0.4)", color: "var(--rose)", fontSize: 12 }}>
          {errorMsg}
        </div>
      )}

      {result && m && (
        <>
          <div className="qv-kpi-grid-4">
            <KpiCard
              label="无噪理想保真度"
              value={`${(m.ideal_fidelity * 100).toFixed(2)}%`}
              sub={`${result.num_qubits}Q · ${result.num_gates} 门 · 基准态矢`}
              tone="blue"
              inset
            />
            <KpiCard
              label="含噪 Hellinger 保真度"
              value={`${(m.noisy_hellinger_fidelity * 100).toFixed(2)}%`}
              sub={`TVD ${m.noisy_tvd.toFixed(4)} · 纯度 ${m.noisy_purity.toFixed(3)}`}
              tone={m.noisy_hellinger_fidelity >= 0.88 ? "amber" : "rose"}
              inset
            />
            <KpiCard
              label="ZNE 缓解后保真度"
              value={`${(m.zne_hellinger_fidelity * 100).toFixed(2)}%`}
              sub={`缓解 TVD ${m.zne_tvd.toFixed(4)} · <Z> ${m.zne_parity_z.toFixed(3)}`}
              tone="emerald"
              inset
            />
            <KpiCard
              label="ZNE 误差压制倍数"
              value={`${m.zne_error_reduction_factor.toFixed(2)}x`}
              sub={`引擎 ${result.elapsed_ms.toFixed(2)} ms · 冯诺依曼熵 ${m.noisy_entropy_bits.toFixed(2)} bits`}
              tone="emerald"
              inset
            />
          </div>

          <div className="qv-grid-2">
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div className="qv-row" style={{ justifyContent: "space-between" }}>
                <span className="qv-card-title">
                  <Activity size={13} color="var(--accent-bright)" />
                  <span>计算基概率分布三路对比</span>
                </span>
                <span className="qv-mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                  {result.shots} shots · {result.engine}
                </span>
              </div>
              <GroupedBarComparisonSvg bars={result.comparison_bars} height={210} />
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div className="qv-row" style={{ justifyContent: "space-between" }}>
                <span className="qv-card-title">幺正门折叠噪声放大外推曲线 (1x / 3x / 5x)</span>
                <span className="qv-mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                  有效 T2 = {result.noise_model.effective_t2_us.toFixed(1)} μs
                </span>
              </div>
              <MultiLinePlotSvg
                xs={result.fold_curve.map((pt) => pt.scale_factor)}
                series={[
                  { label: "态保真度 F", values: result.fold_curve.map((pt) => pt.state_fidelity), color: "var(--accent-bright)" },
                  { label: "奇偶期望 <Z>", values: result.fold_curve.map((pt) => pt.parity_expectation), color: "var(--emerald)" },
                  { label: "态纯度 Tr(rho^2)", values: result.fold_curve.map((pt) => pt.purity), color: "var(--amber)", dashed: true },
                ]}
                xLabel="幺正门折叠倍率 (λ)"
                yLabel="观测量 / 保真度"
                height={210}
              />
            </div>
          </div>
        </>
      )}
    </section>
  );
};
