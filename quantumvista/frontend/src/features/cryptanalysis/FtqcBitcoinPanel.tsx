import React, { useCallback, useEffect, useRef, useState } from "react";
import { Play, ServerCog, ShieldAlert } from "lucide-react";
import type { FtqcBitcoinResponse, ResultSource } from "../../types/cloud";
import { estimateFtqcBitcoinResources } from "../../engine/apiClient";
import { StatusPill } from "../../components/ui/Primitives";
import { FtqcDualAxisSvg, LogLogTimelineSvg, fmtCount, fmtSeconds } from "./CryptanalysisCharts";

const HW_PRESETS: Array<{ id: string; label: string; p: number; tau: number }> = [
  { id: "today", label: "当代超导 (p=1e-3, τ=1μs)", p: 1e-3, tau: 1000 },
  { id: "roadmap", label: "路线图目标 (p=5e-4, τ=400ns)", p: 5e-4, tau: 400 },
  { id: "optimistic", label: "乐观远期 (p=1e-4, τ=100ns)", p: 1e-4, tau: 100 },
  { id: "ion", label: "离子阱慢周期 (p=3e-4, τ=2μs)", p: 3e-4, tau: 2000 },
];

function threatStyle(level: string): { label: string; tone: "rose" | "amber" | "blue" | "emerald" | "default" } {
  const up = level.toUpperCase();
  if (up.startsWith("QUANTUM_SAFE") || up === "NONE" || up === "SAFE") return { label: "抗量子", tone: "emerald" };
  if (up.includes("CRITICAL")) return { label: "致命", tone: "rose" };
  if (up.includes("HIGH")) return { label: "高危", tone: "rose" };
  if (up.includes("MED") || up.includes("MODERATE") || up.includes("ELEVATED")) return { label: "中等", tone: "amber" };
  if (up.includes("LOW")) return { label: "低", tone: "blue" };
  if (up.startsWith("SAFE")) return { label: "安全 · 仅二次加速", tone: "blue" };
  return { label: level, tone: "default" };
}

const ARCH_SHORT: Record<string, string> = {
  surface_2d: "2D Surface Code",
  xzzx_biased: "XZZX Biased",
  litinski_active_volume: "Litinski Active-Volume",
  ibm_gross_qldpc: "IBM Gross qLDPC",
};

const BoolCell: React.FC<{ on: boolean }> = ({ on }) => <StatusPill label={on ? "可破解" : "安全"} tone={on ? "rose" : "emerald"} />;

export const FtqcBitcoinPanel: React.FC<{ onResult: (data: FtqcBitcoinResponse, source: ResultSource) => void }> = ({ onResult }) => {
  const [logP, setLogP] = useState(Math.log10(5e-4));
  const [tau, setTau] = useState(400);
  const [target, setTarget] = useState(0.05);
  const [timelineMode, setTimelineMode] = useState<"time" | "qubits">("time");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<FtqcBitcoinResponse | null>(null);
  const [source, setSource] = useState<ResultSource>("offline");
  const seq = useRef(0);
  const pPhys = Number(Math.pow(10, logP).toPrecision(3));

  const run = useCallback(async () => {
    const id = ++seq.current;
    setRunning(true);
    setError("");
    try {
      const out = await estimateFtqcBitcoinResources({ physical_error_rate: pPhys, cycle_time_ns: tau, target_logical_failure: target });
      if (id !== seq.current) return;
      setResult(out.data);
      setSource(out.source);
      onResult(out.data, out.source);
    } catch (e) {
      if (id === seq.current) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (id === seq.current) setRunning(false);
    }
  }, [pPhys, tau, target, onResult]);

  useEffect(() => {
    const tid = setTimeout(() => run(), 260);
    return () => clearTimeout(tid);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pPhys, tau, target]);

  const tl = result?.timeline_curve ?? [];
  const mempool = result?.bitcoin_mempool_window_sec ?? 600;
  const congestion = result?.congestion_window_sec ?? 3600;

  return (
    <section className="qv-card">
      <div className="qv-card-head">
        <div>
          <div className="qv-card-title">
            <ServerCog size={14} color="var(--accent-bright)" />
            <span>Panel C — 256-Bit secp256k1 容错量子资源估算与 10 分钟内存池抢跑窗口</span>
          </div>
          <div className="qv-card-subtitle">
            对比 4 种 FTQC 架构破解 256-bit ECDLP 所需码距、物理比特与墙钟时间，判定能否在 600s 出块窗口内从内存池广播的公钥反推私钥并 RBF 抢跑
          </div>
        </div>
        <div className="qv-row" style={{ gap: 6 }}>
          {result?.engine && <StatusPill label={result.engine} tone="blue" />}
          <StatusPill label={source === "live" ? "C++20 网关实时" : "浏览器解析模型回退"} tone={source === "live" ? "emerald" : "amber"} dot />
        </div>
      </div>

      <div className="qv-card-elevated qv-ftqc-controls">
        <label className="qv-field" style={{ flex: "1 1 240px" }}>
          <span className="qv-field-label-row">
            <span>物理门错误率 p<sub>phys</sub></span>
            <span className="qv-mono" style={{ color: "var(--amber)" }}>{pPhys.toExponential(2)}</span>
          </span>
          <input type="range" className="qv-range" min={-4} max={Math.log10(5e-3)} step={0.02} value={logP} onChange={(e) => setLogP(Number(e.target.value))} />
        </label>
        <label className="qv-field" style={{ flex: "1 1 220px" }}>
          <span className="qv-field-label-row">
            <span>QEC 周期 τ<sub>cycle</sub></span>
            <span className="qv-mono" style={{ color: "var(--accent-bright)" }}>{tau} ns</span>
          </span>
          <input type="range" className="qv-range" min={50} max={2000} step={10} value={tau} onChange={(e) => setTau(Number(e.target.value))} />
        </label>
        <label className="qv-field" style={{ flex: "0 0 150px" }}>
          <span>目标逻辑失败率</span>
          <select className="qv-select qv-mono" value={target} onChange={(e) => setTarget(Number(e.target.value))}>
            {[0.01, 0.05, 0.1, 0.25].map((v) => (
              <option key={v} value={v}>{v}</option>
            ))}
          </select>
        </label>
        <div className="qv-field" style={{ flex: "2 1 360px" }}>
          <span>硬件情景预设</span>
          <div className="qv-row" style={{ gap: 6 }}>
            {HW_PRESETS.map((hp) => (
              <button
                key={hp.id}
                type="button"
                className={`qv-btn sm ${Math.abs(pPhys - hp.p) / hp.p < 0.02 && tau === hp.tau ? "primary" : ""}`}
                onClick={() => {
                  setLogP(Math.log10(hp.p));
                  setTau(hp.tau);
                }}
              >
                {hp.label}
              </button>
            ))}
          </div>
        </div>
        <button type="button" className="qv-btn primary" disabled={running} onClick={() => run()} style={{ alignSelf: "flex-end" }}>
          <Play size={13} />
          <span>{running ? "估算中..." : "重新估算"}</span>
        </button>
      </div>

      {error && (
        <div className="qv-inline-alert rose">
          <ShieldAlert size={13} />
          <span>{error}</span>
        </div>
      )}

      <div className="qv-grid-2">
        <div className="qv-crypto-chart">
          <div className="qv-chart-caption">
            <span>4 架构双轴对比：物理比特 (左) vs 破解耗时 (右)</span>
            <span className="qv-mono" style={{ color: "var(--amber)" }}>— {mempool}s / {congestion}s 参考线</span>
          </div>
          <FtqcDualAxisSvg
            architectures={(result?.architectures ?? []).map((a) => ({ ...a, arch_name: ARCH_SHORT[a.arch_id] ?? a.arch_name }))}
            mempoolSec={mempool}
            congestionSec={congestion}
          />
        </div>
        <div className="qv-crypto-chart">
          <div className="qv-chart-caption">
            <span>物理错误率扫描 · 表面码 vs qLDPC</span>
            <div className="qv-tabs">
              <button type="button" className={`qv-tab ${timelineMode === "time" ? "active" : ""}`} onClick={() => setTimelineMode("time")}>破解耗时</button>
              <button type="button" className={`qv-tab ${timelineMode === "qubits" ? "active" : ""}`} onClick={() => setTimelineMode("qubits")}>物理比特</button>
            </div>
          </div>
          <LogLogTimelineSvg
            xs={tl.map((t) => t.physical_error_rate)}
            series={
              timelineMode === "time"
                ? [
                    { label: "Surface 破解耗时", values: tl.map((t) => t.surface_break_sec), color: "var(--accent)" },
                    { label: "qLDPC 破解耗时", values: tl.map((t) => t.qldpc_break_sec), color: "var(--emerald)", dashed: true },
                  ]
                : [
                    { label: "Surface 物理比特", values: tl.map((t) => t.surface_qubits), color: "var(--accent)" },
                    { label: "qLDPC 物理比特", values: tl.map((t) => t.qldpc_qubits), color: "var(--emerald)", dashed: true },
                  ]
            }
            refLines={
              timelineMode === "time"
                ? [
                    { value: mempool, label: `${mempool}s 内存池`, color: "var(--amber)" },
                    { value: congestion, label: `${congestion}s 拥堵`, color: "var(--rose)" },
                  ]
                : []
            }
            markerX={pPhys}
            xLabel="物理门错误率 p_phys (log)"
            yLabel={timelineMode === "time" ? "破解耗时 s (log)" : "物理量子比特 (log)"}
            yFormatter={timelineMode === "time" ? fmtSeconds : fmtCount}
            yTickFormatter={timelineMode === "time" ? fmtSeconds : fmtCount}
          />
        </div>
      </div>

      {result && (
        <>
          <div className="qv-table-wrap">
            <table className="qv-table compact">
              <thead>
                <tr>
                  <th>FTQC 架构</th>
                  <th>码距 d</th>
                  <th>逻辑比特</th>
                  <th>Toffoli 门</th>
                  <th>T 工厂</th>
                  <th>物理比特</th>
                  <th>破解耗时</th>
                  <th>静态 P2PK / P2TR</th>
                  <th>600s 内存池抢跑</th>
                  <th>3600s 拥堵窗口</th>
                </tr>
              </thead>
              <tbody>
                {result.architectures.map((a) => (
                  <tr key={a.arch_id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{ARCH_SHORT[a.arch_id] ?? a.arch_name}</div>
                      <div style={{ fontSize: 10.5, color: "var(--text-muted)" }}>{a.arch_name}</div>
                    </td>
                    <td className="qv-mono">{a.code_distance_d}</td>
                    <td className="qv-mono">{fmtCount(a.logical_qubits)}</td>
                    <td className="qv-mono">{a.toffoli_gates > 0 ? a.toffoli_gates.toExponential(2) : "—"}</td>
                    <td className="qv-mono">{a.t_factories}</td>
                    <td className="qv-mono" style={{ color: "var(--accent-bright)", fontWeight: 600 }}>{fmtCount(a.physical_qubits)}</td>
                    <td className="qv-mono" style={{ color: a.breaks_mempool_600s ? "var(--rose)" : "var(--text-primary)", fontWeight: 600 }}>{fmtSeconds(a.break_time_sec)}</td>
                    <td><BoolCell on={a.breaks_static_p2pk_p2tr} /></td>
                    <td><BoolCell on={a.breaks_mempool_600s} /></td>
                    <td><BoolCell on={a.breaks_congestion_3600s} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="qv-card-title" style={{ marginTop: 2 }}>密码学目标量子威胁矩阵</div>
          <div className="qv-table-wrap">
            <table className="qv-table compact">
              <thead>
                <tr>
                  <th>密码学目标</th>
                  <th>量子算法</th>
                  <th>经典安全位</th>
                  <th>量子安全位</th>
                  <th>逻辑比特</th>
                  <th>物理比特 (表面码)</th>
                  <th>物理比特 (qLDPC)</th>
                  <th>估算耗时</th>
                  <th>威胁等级</th>
                </tr>
              </thead>
              <tbody>
                {result.targets_comparison.map((t) => {
                  const ts = threatStyle(t.threat_level);
                  const infeasible = t.estimated_runtime_sec === null || t.estimated_runtime_sec > 3.156e7 * 1e6;
                  return (
                    <tr key={t.target}>
                      <td style={{ fontWeight: 600 }}>{t.target}</td>
                      <td style={{ color: "var(--text-secondary)" }}>{t.algorithm}</td>
                      <td className="qv-mono">{t.classical_security_bits}</td>
                      <td className="qv-mono" style={{ color: t.quantum_security_bits === 0 ? "var(--rose)" : "var(--emerald)", fontWeight: 600 }}>{t.quantum_security_bits}</td>
                      <td className="qv-mono">{fmtCount(t.logical_qubits)}</td>
                      <td className="qv-mono">{fmtCount(t.physical_qubits_surface)}</td>
                      <td className="qv-mono">{fmtCount(t.physical_qubits_qldpc)}</td>
                      <td className="qv-mono">{infeasible ? <span title={t.estimated_runtime_sec !== null ? fmtSeconds(t.estimated_runtime_sec) : undefined}>不可行{t.estimated_runtime_sec !== null ? ` (${fmtSeconds(t.estimated_runtime_sec)})` : ""}</span> : fmtSeconds(t.estimated_runtime_sec)}</td>
                      <td>
                        <div style={{ display: "flex", flexDirection: "column", gap: 2, alignItems: "flex-start" }}>
                          <StatusPill label={ts.label} tone={ts.tone} dot />
                          <span className="qv-mono" style={{ fontSize: 9.5, color: "var(--text-muted)" }}>{t.threat_level}</span>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="qv-field-note">
            {source === "live"
              ? "数据来自 C++20 引擎 qv_ftqc_bitcoin_resource_estimate：结合 Roetteler et al. 2017、Webber et al. 2022、Litinski 2023 与 IBM [[144,12,12]] Gross 码文献参数的模型化估算，非真实硬件测量。"
              : "离线解析模型 (浏览器回退)：p_L ≈ 0.1·(p/p_th)^((d+1)/2)，按目标失败率选取最小码距；逻辑资源参照 Roetteler et al. 2017 与 Litinski 2023 文献量级，仅供教学对比。"}
          </div>
        </>
      )}
    </section>
  );
};
