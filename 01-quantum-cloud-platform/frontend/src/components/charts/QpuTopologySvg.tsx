import React, { useState } from "react";
import { CouplerCalibrationSpec, QpuBackendProfile, QubitCalibrationSpec } from "../../types/cloud";

export type TopologyMetric = "t1" | "readout" | "error_2q";

interface Props {
  backend: QpuBackendProfile;
  metric: TopologyMetric;
  selectedQubit: number | null;
  selectedCoupler?: { u: number; v: number } | null;
  activeLayout?: number[];
  onSelectQubit: (qid: number) => void;
  onSelectCoupler?: (coupler: CouplerCalibrationSpec) => void;
  height?: number;
}

function qualityColor(score01: number): string {
  if (score01 >= 0.72) return "var(--emerald)";
  if (score01 >= 0.45) return "var(--accent-bright)";
  if (score01 >= 0.24) return "var(--amber)";
  return "var(--rose)";
}

function qubitScore(q: QubitCalibrationSpec, metric: TopologyMetric): number {
  if (metric === "t1") return Math.min(1, Math.max(0.05, q.t1_us / 180));
  if (metric === "readout") {
    const err = q.readout_error ?? (q.readout_e01 + q.readout_e10) / 2;
    return Math.min(1, Math.max(0.05, 1 - err / 0.04));
  }
  return Math.min(1, Math.max(0.05, 1 - q.error_1q / 0.002));
}

function couplerScore(c: CouplerCalibrationSpec): number {
  return Math.min(1, Math.max(0.05, 1 - c.error_2q / 0.035));
}

export const QpuTopologySvg: React.FC<Props> = ({
  backend,
  metric,
  selectedQubit,
  selectedCoupler = null,
  activeLayout = [],
  onSelectQubit,
  onSelectCoupler,
  height = 310,
}) => {
  const [hoveredQ, setHoveredQ] = useState<QubitCalibrationSpec | null>(null);
  const [hoveredC, setHoveredC] = useState<CouplerCalibrationSpec | null>(null);

  const vbW = 620;
  const vbH = 320;
  const padX = 56;
  const padY = 44;

  const coordMap = new Map<number, { x: number; y: number; q: QubitCalibrationSpec }>();
  backend.qubits.forEach((q) => {
    const x = padX + q.x_pos * (vbW - padX * 2);
    const y = padY + q.y_pos * (vbH - padY * 2);
    coordMap.set(q.qubit_id, { x, y, q });
  });

  const dense = backend.couplers.length > 24;

  return (
    <div style={{ width: "100%", display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ position: "relative" }}>
        <svg
          viewBox={`0 0 ${vbW} ${vbH}`}
          style={{
            width: "100%",
            height,
            borderRadius: "var(--radius-md)",
            background: "var(--chart-surface)",
            border: "1px solid var(--border-hairline)",
            display: "block",
          }}
        >
          <defs>
            <pattern id="qv-topo-grid" width="32" height="32" patternUnits="userSpaceOnUse">
              <path d="M 32 0 L 0 0 0 32" fill="none" stroke="var(--chart-grid)" strokeWidth="0.6" />
            </pattern>
          </defs>
          <rect width={vbW} height={vbH} fill="url(#qv-topo-grid)" opacity={0.55} />

          {/* Coupler Edges & 2Q Fidelity Pills */}
          {backend.couplers.map((c) => {
            const p1 = coordMap.get(c.u);
            const p2 = coordMap.get(c.v);
            if (!p1 || !p2) return null;
            const isSel =
              selectedCoupler !== null &&
              ((selectedCoupler.u === c.u && selectedCoupler.v === c.v) ||
                (selectedCoupler.u === c.v && selectedCoupler.v === c.u));
            const isHov = hoveredC !== null && hoveredC.u === c.u && hoveredC.v === c.v;
            const bothMapped = activeLayout.includes(c.u) && activeLayout.includes(c.v);
            const col =
              metric === "error_2q" || isSel || isHov
                ? qualityColor(couplerScore(c))
                : bothMapped
                ? "var(--accent)"
                : "var(--border-strong)";

            const mx = (p1.x + p2.x) / 2;
            const my = (p1.y + p2.y) / 2;
            const showPill = !dense && (metric === "error_2q" || isSel || isHov || backend.couplers.length <= 18);

            return (
              <g
                key={`${c.u}-${c.v}`}
                style={{ cursor: onSelectCoupler ? "pointer" : "default" }}
                onClick={() => onSelectCoupler?.(c)}
                onMouseEnter={() => setHoveredC(c)}
                onMouseLeave={() => setHoveredC(null)}
              >
                <title>{`耦合边 Q${c.u}-Q${c.v} | F_2Q=${(c.cx_fidelity * 100).toFixed(2)}% | 误差=${(c.error_2q * 100).toFixed(2)}% | ${c.gate_2q_ns}ns`}</title>
                <line x1={p1.x} y1={p1.y} x2={p2.x} y2={p2.y} stroke="transparent" strokeWidth={14} />
                <line
                  x1={p1.x}
                  y1={p1.y}
                  x2={p2.x}
                  y2={p2.y}
                  stroke={col}
                  strokeWidth={isSel || isHov ? 4.0 : dense ? 1.25 : bothMapped ? 3.2 : 2.2}
                  strokeOpacity={dense && !isSel && !isHov ? 0.42 : 0.92}
                />
                {showPill && (
                  <g transform={`translate(${mx}, ${my})`} opacity={metric === "error_2q" || isSel || isHov ? 1 : 0.78}>
                    <rect
                      x={-19}
                      y={-7.5}
                      width={38}
                      height={15}
                      rx={4}
                      fill="var(--bg-surface)"
                      stroke={metric === "error_2q" || isSel || isHov ? col : "var(--border-hairline)"}
                      strokeWidth={metric === "error_2q" || isSel || isHov ? 1.1 : 0.8}
                    />
                    <text
                      textAnchor="middle"
                      y={3}
                      fontSize={8.5}
                      fontWeight={metric === "error_2q" || isSel || isHov ? 650 : 500}
                      fontFamily="var(--font-mono)"
                      fill={metric === "error_2q" || isSel || isHov ? "var(--text-primary)" : "var(--text-secondary)"}
                    >
                      {(c.cx_fidelity * 100).toFixed(1)}%
                    </text>
                  </g>
                )}
              </g>
            );
          })}

          {/* Physical Qubit Nodes */}
          {backend.qubits.map((q) => {
            const pt = coordMap.get(q.qubit_id);
            if (!pt) return null;
            const sel = selectedQubit === q.qubit_id;
            const hov = hoveredQ?.qubit_id === q.qubit_id;
            const mappedIdx = activeLayout.indexOf(q.qubit_id);
            const ringColor = qualityColor(qubitScore(q, metric));
            const metricVal =
              metric === "t1"
                ? `${q.t1_us > 999 ? ">1ms" : `${Math.round(q.t1_us)}us`}`
                : metric === "readout"
                ? `${((1 - q.readout_error) * 100).toFixed(1)}%`
                : `${(q.error_1q * 100).toFixed(2)}%`;

            return (
              <g
                key={q.qubit_id}
                transform={`translate(${pt.x}, ${pt.y})`}
                style={{ cursor: "pointer" }}
                onClick={() => onSelectQubit(q.qubit_id)}
                onMouseEnter={() => setHoveredQ(q)}
                onMouseLeave={() => setHoveredQ(null)}
              >
                <title>{`比特 Q${q.qubit_id} | 频率=${q.freq_ghz.toFixed(3)} GHz | T1=${q.t1_us}μs | T2=${q.t2_us}μs | 读出保真=${((1 - q.readout_error) * 100).toFixed(2)}%`}</title>
                {mappedIdx >= 0 && (
                  <circle r={27} fill="var(--accent-soft)" stroke="var(--accent)" strokeWidth={1.2} strokeDasharray="3 2" />
                )}
                {(sel || hov) && (
                  <circle r={25} fill="none" stroke={sel ? "var(--text-primary)" : "var(--accent-bright)"} strokeWidth={sel ? 2 : 1.3} />
                )}
                <circle r={20} fill="var(--bg-surface)" stroke={ringColor} strokeWidth={sel ? 2.6 : 2} />
                <text
                  y={-2}
                  textAnchor="middle"
                  fontSize={11.5}
                  fontWeight={700}
                  fontFamily="var(--font-mono)"
                  fill="var(--text-primary)"
                >
                  Q{q.qubit_id}
                </text>
                <text y={10} textAnchor="middle" fontSize={8.5} fontFamily="var(--font-mono)" fill="var(--text-muted)">
                  {metricVal}
                </text>
                {mappedIdx >= 0 && (
                  <g transform="translate(18, -22)">
                    <rect x={-14} y={-8} width={28} height={15} rx={4} fill="var(--accent)" />
                    <text
                      y={2.5}
                      textAnchor="middle"
                      fontSize={9}
                      fontWeight={700}
                      fontFamily="var(--font-mono)"
                      fill="#ffffff"
                    >
                      q[{mappedIdx}]
                    </text>
                  </g>
                )}
              </g>
            );
          })}
        </svg>

        {/* Crisp Hover Telemetry Readout Pill */}
        {(hoveredQ || hoveredC) && (
          <div
            className="qv-mono"
            style={{
              position: "absolute",
              top: 10,
              right: 10,
              padding: "4px 9px",
              borderRadius: "var(--radius-sm)",
              background: "var(--bg-surface)",
              border: "1px solid var(--border-strong)",
              fontSize: 11,
              color: "var(--text-primary)",
              pointerEvents: "none",
            }}
          >
            {hoveredQ
              ? `Q${hoveredQ.qubit_id} | f=${hoveredQ.freq_ghz.toFixed(3)} GHz | T1=${hoveredQ.t1_us > 999 ? ">1ms" : `${hoveredQ.t1_us}μs`} | 读出=${((1 - hoveredQ.readout_error) * 100).toFixed(2)}%`
              : hoveredC
              ? `耦合边 Q${hoveredC.u}-Q${hoveredC.v} | F_2Q=${(hoveredC.cx_fidelity * 100).toFixed(2)}% | 误差=${(hoveredC.error_2q * 100).toFixed(2)}% | ${hoveredC.gate_2q_ns}ns`
              : ""}
          </div>
        )}
      </div>

      <div className="qv-row" style={{ justifyContent: "space-between", fontSize: 11, color: "var(--text-muted)" }}>
        <div className="qv-row" style={{ gap: 12 }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span className="qv-dot" style={{ background: "var(--emerald)" }} /> 高保真比特
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span className="qv-dot" style={{ background: "var(--accent-bright)" }} /> 标准可用
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span className="qv-dot" style={{ background: "var(--amber)" }} /> 噪声偏高
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span className="qv-dot" style={{ background: "var(--rose)" }} /> 边缘热缺陷
          </span>
        </div>
        <span className="qv-mono">边标签: 2Q CX 保真度 · 点击节点或耦合边检视噪声模型参数</span>
      </div>
    </div>
  );
};
