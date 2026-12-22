import React, { useEffect, useState } from "react";
import { Play, RefreshCw, Shuffle } from "lucide-react";
import { SurfaceCodeShotResponse } from "../../types/cloud";
import { runAdvancedSolver, runSurfaceCodeShot } from "../../engine/apiClient";
import { KpiCard, StatusPill } from "../../components/ui/Primitives";
import { MultiLinePlotSvg } from "../../components/charts/ScientificSvgCharts";

const NEXT_PAULI: Record<string, string | null> = { "": "X", X: "Y", Y: "Z", Z: null };

export const SurfaceLatticeTab: React.FC = () => {
  const [distance, setDistance] = useState<3 | 5 | 7 | 9>(5);
  const [errors, setErrors] = useState<Record<string, string>>({ "6": "X", "12": "Z", "17": "Y" });
  const [shot, setShot] = useState<SurfaceCodeShotResponse | null>(null);
  const [pPhys, setPPhys] = useState(0.04);
  const [biasEta, setBiasEta] = useState(100);
  const [xzzxData, setXzzxData] = useState<Record<string, any> | null>(null);
  const [softData, setSoftData] = useState<Record<string, any> | null>(null);
  const [running, setRunning] = useState("");

  const decode = async (d: number, errs: Record<string, string>) => {
    setShot(await runSurfaceCodeShot(d, errs, "both"));
  };

  useEffect(() => {
    decode(distance, errors);
  }, []);

  const switchDistance = (d: 3 | 5 | 7 | 9) => {
    setDistance(d);
    const seedErr: Record<string, string> =
      d === 3
        ? { "4": "Y" }
        : d === 5
        ? { "6": "X", "12": "Z", "17": "Y" }
        : d === 7
        ? { "10": "X", "24": "Y", "32": "Z" }
        : { "14": "X", "40": "Y", "58": "Z" };
    setErrors(seedErr);
    decode(d, seedErr);
  };

  const toggleQubit = (idx: number) => {
    const k = String(idx);
    const nxt = NEXT_PAULI[errors[k] ?? ""];
    const nextMap = { ...errors };
    if (nxt) nextMap[k] = nxt;
    else delete nextMap[k];
    setErrors(nextMap);
    decode(distance, nextMap);
  };

  const injectSampleNoise = () => {
    const n = distance * distance;
    const nextMap: Record<string, string> = {};
    const pzRatio = biasEta / (biasEta + 2);
    for (let i = 0; i < n; i++) {
      if (Math.random() < Math.max(0.04, pPhys * 3)) {
        nextMap[String(i)] = Math.random() < pzRatio ? "Z" : Math.random() < 0.5 ? "X" : "Y";
      }
    }
    setErrors(nextMap);
    decode(distance, nextMap);
  };

  const handleRunBiasedAndSoft = async () => {
    setRunning("biased");
    try {
      const [xz, sf] = await Promise.all([
        runAdvancedSolver("xzzx_biased_qec", { distance, bias_eta: biasEta, trials: 4000 }),
        runAdvancedSolver("soft_iq_llr_qec", { p_data_per_round: pPhys, trials_per_point: 10000 }),
      ]);
      setXzzxData(xz);
      setSoftData(sf);
    } finally {
      setRunning("");
    }
  };

  const layout = shot?.layout;
  const mwpm = shot?.decoders?.mwpm;
  const uf = shot?.decoders?.union_find;
  const trigZ = new Set(shot?.triggered_z_stabilizers ?? []);
  const trigX = new Set(shot?.triggered_x_stabilizers ?? []);
  const corrSet = new Set([...(mwpm?.x_correction_qubits ?? []), ...(mwpm?.z_correction_qubits ?? [])]);

  const stepPx = distance === 3 ? 82 : distance === 5 ? 58 : distance === 7 ? 42 : 34;
  const padPx = Math.round(stepPx * 1.02);
  const svgSize = padPx * 2 + (distance - 1) * stepPx;

  const dataNodes: Array<{ id: number; row: number; col: number }> = Array.isArray(layout?.data_qubits)
    ? layout.data_qubits
    : Array.isArray(layout?.data_coords)
    ? layout.data_coords.map(([row, col], id) => ({ id, row, col }))
    : [];
  const zPlaquettes = Array.isArray(layout?.z_plaquettes) ? layout.z_plaquettes : [];
  const xPlaquettes = Array.isArray(layout?.x_plaquettes) ? layout.x_plaquettes : [];

  const softPoints: any[] = Array.isArray(softData?.sweep ?? softData?.snr_sweep)
    ? (softData?.sweep ?? softData?.snr_sweep)
    : [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="qv-grid-main-side">
        {/* 交互式旋转表面码晶格 */}
        <section className="qv-card">
          <div className="qv-card-head">
            <div>
              <div className="qv-card-title">旋转表面码晶格 (d = {distance})</div>
              <div className="qv-card-subtitle">点击任意数据比特循环注入 无 -&gt; X -&gt; Y -&gt; Z 错误，实时触发伴随式与 MWPM 匹配链</div>
            </div>

            <div className="qv-row" style={{ gap: 5 }}>
              {([3, 5, 7, 9] as const).map((d) => (
                <button
                  key={d}
                  type="button"
                  className={`qv-btn sm ${distance === d ? "primary" : ""}`}
                  onClick={() => switchDistance(d)}
                >
                  d={d}
                </button>
              ))}
              <button type="button" className="qv-btn sm" onClick={injectSampleNoise}>
                <Shuffle size={12} />
                <span>随机采样</span>
              </button>
              <button
                type="button"
                className="qv-btn sm"
                onClick={() => {
                  setErrors({});
                  decode(distance, {});
                }}
              >
                <RefreshCw size={12} />
                <span>清空错误</span>
              </button>
            </div>
          </div>

          <div style={{ display: "flex", justifyContent: "center" }}>
            {layout && (
              <svg
                viewBox={`0 0 ${svgSize} ${svgSize}`}
                style={{
                  width: "100%",
                  maxWidth: 420,
                  borderRadius: "var(--radius-md)",
                  background: "var(--chart-surface)",
                  border: "1px solid var(--border-hairline)",
                }}
              >
                {zPlaquettes.map((p) => {
                  const lit = trigZ.has(p.id);
                  const cx = padPx + p.col * stepPx;
                  const cy = padPx + p.row * stepPx;
                  const box = p.is_boundary ? stepPx * 0.68 : stepPx * 0.88;
                  return (
                    <g key={`z-${p.id}`}>
                      <rect
                        x={cx - box / 2}
                        y={cy - box / 2}
                        width={box}
                        height={box}
                        rx={4}
                        fill={lit ? "rgba(16,185,129,0.45)" : "rgba(16,185,129,0.10)"}
                        stroke={lit ? "var(--emerald)" : "rgba(16,185,129,0.32)"}
                        strokeWidth={lit ? 2 : 1}
                      />
                      <text
                        x={cx}
                        y={cy + 3.5}
                        textAnchor="middle"
                        fontSize={distance >= 9 ? 7.5 : 9.5}
                        fontFamily="var(--font-mono)"
                        fontWeight={700}
                        fill={lit ? "#ffffff" : "var(--emerald)"}
                      >
                        Z{p.id}
                      </text>
                    </g>
                  );
                })}

                {xPlaquettes.map((p) => {
                  const lit = trigX.has(p.id);
                  const cx = padPx + p.col * stepPx;
                  const cy = padPx + p.row * stepPx;
                  const box = p.is_boundary ? stepPx * 0.68 : stepPx * 0.88;
                  return (
                    <g key={`x-${p.id}`}>
                      <rect
                        x={cx - box / 2}
                        y={cy - box / 2}
                        width={box}
                        height={box}
                        rx={4}
                        fill={lit ? "rgba(245,158,11,0.45)" : "rgba(245,158,11,0.09)"}
                        stroke={lit ? "var(--amber)" : "rgba(245,158,11,0.3)"}
                        strokeWidth={lit ? 2 : 1}
                      />
                      <text
                        x={cx}
                        y={cy + 3.5}
                        textAnchor="middle"
                        fontSize={distance >= 9 ? 7.5 : 9.5}
                        fontFamily="var(--font-mono)"
                        fontWeight={700}
                        fill={lit ? "#ffffff" : "var(--amber)"}
                      >
                        X{p.id}
                      </text>
                    </g>
                  );
                })}

                {(mwpm?.x_chains ?? []).map((ch, idx) => {
                  const pU = zPlaquettes.find((p) => p.id === ch.u);
                  const pV = zPlaquettes.find((p) => p.id === ch.v);
                  if (!pU || !pV) return null;
                  return (
                    <line
                      key={`xch-${idx}`}
                      x1={padPx + pU.col * stepPx}
                      y1={padPx + pU.row * stepPx}
                      x2={padPx + pV.col * stepPx}
                      y2={padPx + pV.row * stepPx}
                      stroke="var(--emerald)"
                      strokeWidth={2.4}
                      strokeDasharray="5 3"
                      strokeOpacity={0.92}
                    />
                  );
                })}
                {(mwpm?.z_chains ?? []).map((ch, idx) => {
                  const pU = xPlaquettes.find((p) => p.id === ch.u);
                  const pV = xPlaquettes.find((p) => p.id === ch.v);
                  if (!pU || !pV) return null;
                  return (
                    <line
                      key={`zch-${idx}`}
                      x1={padPx + pU.col * stepPx}
                      y1={padPx + pU.row * stepPx}
                      x2={padPx + pV.col * stepPx}
                      y2={padPx + pV.row * stepPx}
                      stroke="var(--amber)"
                      strokeWidth={2.4}
                      strokeDasharray="5 3"
                      strokeOpacity={0.92}
                    />
                  );
                })}

                {dataNodes.map((dq) => {
                  const idx = dq.id;
                  const cx = padPx + dq.col * stepPx;
                  const cy = padPx + dq.row * stepPx;
                  const err = errors[String(idx)];
                  const hasCorr = corrSet.has(idx);
                  const radius = distance >= 9 ? 9.5 : distance === 7 ? 11.5 : 13.5;
                  const fill =
                    err === "X"
                      ? "var(--rose)"
                      : err === "Y"
                      ? "var(--amber)"
                      : err === "Z"
                      ? "var(--accent)"
                      : "var(--bg-surface)";
                  return (
                    <g key={`dq-${idx}`} style={{ cursor: "pointer" }} onClick={() => toggleQubit(idx)}>
                      {hasCorr && (
                        <circle
                          cx={cx}
                          cy={cy}
                          r={radius + 4}
                          fill="none"
                          stroke="var(--accent-bright)"
                          strokeWidth={1.8}
                          strokeDasharray="3 2"
                        />
                      )}
                      <circle
                        cx={cx}
                        cy={cy}
                        r={radius}
                        fill={fill}
                        stroke={err ? "#ffffff" : "var(--border-strong)"}
                        strokeWidth={1.4}
                      />
                      <text
                        x={cx}
                        y={cy + 3}
                        textAnchor="middle"
                        fontSize={distance >= 9 ? 7.5 : 9.5}
                        fontFamily="var(--font-mono)"
                        fontWeight={700}
                        fill={err ? "#ffffff" : "var(--text-primary)"}
                      >
                        {err ? `${err}${idx}` : idx}
                      </text>
                    </g>
                  );
                })}
              </svg>
            )}
          </div>

          <div className="qv-row" style={{ justifyContent: "space-between", fontSize: 11, color: "var(--text-muted)" }}>
            <span>数据比特: {distance * distance} · 辅助比特: {distance * distance - 1} · 总物理比特: {2 * distance * distance - 1}Q</span>
            <span className="qv-mono">红=X · 琥珀=Y · 蓝=Z · 虚线=MWPM 纠错链</span>
          </div>
        </section>

        {/* 伴随式解码器与偏置/软判决控件 */}
        <aside className="qv-card">
          <div className="qv-card-title">实时伴随式解码器 (MWPM vs Union-Find)</div>

          <div className="qv-kpi-grid-2">
            <KpiCard label="触发 Z 稳定子数" value={shot?.triggered_z_stabilizers.length ?? 0} tone="emerald" inset />
            <KpiCard label="触发 X 稳定子数" value={shot?.triggered_x_stabilizers.length ?? 0} tone="amber" inset />
          </div>

          {mwpm && uf && (
            <div className="qv-table-wrap">
              <table className="qv-table">
                <thead>
                  <tr>
                    <th>解码器</th>
                    <th>逻辑态保护</th>
                    <th>解码耗时</th>
                    <th>修正操作</th>
                  </tr>
                </thead>
                <tbody>
                  {[mwpm, uf].map((d) => (
                    <tr key={d.decoder}>
                      <td style={{ fontWeight: 600 }}>{d.decoder}</td>
                      <td>
                        <StatusPill
                          label={d.logical_preserved ? "完整保护" : "逻辑翻转"}
                          tone={d.logical_preserved ? "emerald" : "rose"}
                          dot
                        />
                      </td>
                      <td className="qv-mono">{d.elapsed_us.toFixed(1)} μs</td>
                      <td className="qv-mono">
                        X:{d.x_correction_qubits.length} Z:{d.z_correction_qubits.length}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div style={{ borderTop: "1px solid var(--border-hairline)", paddingTop: 12, display: "flex", flexDirection: "column", gap: 10 }}>
            <div className="qv-card-title">XZZX 偏置噪声与 Soft-IQ LLR MAP 控件</div>

            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5 }}>
              <div className="qv-row" style={{ justifyContent: "space-between" }}>
                <span style={{ color: "var(--text-secondary)" }}>物理错误率 (p)</span>
                <span className="qv-mono">{(pPhys * 100).toFixed(2)}%</span>
              </div>
              <input
                type="range"
                min={0.002}
                max={0.05}
                step={0.001}
                value={pPhys}
                onChange={(e) => setPPhys(Number(e.target.value))}
              />
            </label>

            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5 }}>
              <div className="qv-row" style={{ justifyContent: "space-between" }}>
                <span style={{ color: "var(--text-secondary)" }}>Z 偏置不对称度 (η = p_Z / p_X)</span>
                <span className="qv-mono">η = {biasEta}</span>
              </div>
              <input
                type="range"
                min={1}
                max={500}
                step={10}
                value={biasEta}
                onChange={(e) => setBiasEta(Number(e.target.value))}
              />
            </label>

            <button type="button" className="qv-btn primary" disabled={running === "biased"} onClick={handleRunBiasedAndSoft}>
              <Play size={12} />
              <span>{running === "biased" ? "正在运行 C++20 XZZX 与 Soft-IQ..." : "运行 XZZX 偏置与 Soft-IQ MAP 基准"}</span>
            </button>

            {xzzxData && (
              <div className="qv-kpi-grid-2">
                <KpiCard
                  label="CSS 表面码 LER (p=10%)"
                  value={xzzxData.p0p10_css_ler !== undefined ? Number(xzzxData.p0p10_css_ler).toExponential(2) : "—"}
                  inset
                />
                <KpiCard
                  label="XZZX 偏置 LER (p=10%)"
                  value={
                    xzzxData.p0p10_xzzx_ler !== undefined
                      ? `${Number(xzzxData.p0p10_xzzx_ler).toExponential(2)} (${Number(xzzxData.p0p10_suppression_factor ?? 1).toFixed(1)}x)`
                      : "—"
                  }
                  tone="emerald"
                  inset
                />
              </div>
            )}

            {softPoints.length > 1 && (
              <MultiLinePlotSvg
                xs={softPoints.map((pt, i) => Number(pt.snr ?? pt.readout_snr ?? i + 1))}
                series={[
                  { label: "硬判决 LER", values: softPoints.map((pt) => Math.max(1e-4, Number(pt.ler_hard ?? pt.hard_ler ?? 0.05))), color: "var(--rose)", dashed: true },
                  { label: "Soft-IQ LLR MAP", values: softPoints.map((pt) => Math.max(1e-4, Number(pt.ler_soft_iq ?? pt.soft_ler ?? pt.ler_soft ?? 0.01))), color: "var(--emerald)" },
                ]}
                xLabel="读出信噪比 (SNR)"
                yLabel="LER (log10)"
                logY
                height={165}
              />
            )}
          </div>
        </aside>
      </div>
    </div>
  );
};
