import React, { useMemo, useState } from "react";
import type {
  EcPoint,
  EcdlpShorPeak,
  FtqcArchitectureEstimate,
  GroverPowTrajectoryPoint,
} from "../../types/cloud";
import { AffinePoint, pointKey } from "../../engine/ellipticCurve";

// ------------------------------------------------------------------ formatters
export function fmtSeconds(sec: number | null | undefined): string {
  if (sec === null || sec === undefined || !Number.isFinite(sec)) return "—";
  const s = Math.abs(sec);
  if (s < 1e-3) return `${(sec * 1e6).toFixed(1)} μs`;
  if (s < 1) return `${(sec * 1e3).toFixed(1)} ms`;
  if (s < 120) return `${sec.toFixed(1)} s`;
  if (s < 7200) return `${(sec / 60).toFixed(1)} min`;
  if (s < 172800) return `${(sec / 3600).toFixed(1)} h`;
  if (s < 3.156e7 * 2) return `${(sec / 86400).toFixed(1)} 天`;
  return `${(sec / 3.156e7).toExponential(1)} 年`;
}

export function fmtCount(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  const a = Math.abs(v);
  if (a >= 1e12) return `${(v / 1e12).toFixed(2)}T`;
  if (a >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
  if (a >= 1e4) return `${(v / 1e3).toFixed(1)}k`;
  return Number.isInteger(v) ? v.toLocaleString() : v.toFixed(2);
}

export function fmtProb(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  if (v !== 0 && Math.abs(v) < 1e-3) return v.toExponential(2);
  return `${(v * 100).toFixed(digits)}%`;
}

const svgFrame: React.CSSProperties = {
  width: "100%",
  height: "auto",
  display: "block",
  borderRadius: "var(--radius-sm)",
  background: "var(--chart-surface)",
  border: "1px solid var(--border-hairline)",
};

const HoverPill: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div
    className="qv-mono"
    style={{
      position: "absolute",
      top: 8,
      right: 10,
      padding: "4px 8px",
      borderRadius: "var(--radius-sm)",
      background: "var(--bg-surface)",
      border: "1px solid var(--border-strong)",
      fontSize: 10.5,
      color: "var(--text-primary)",
      display: "flex",
      gap: 10,
      pointerEvents: "none",
      boxShadow: "var(--shadow-popover)",
      maxWidth: "70%",
      flexWrap: "wrap",
    }}
  >
    {children}
  </div>
);

// ------------------------------------------------------------------ (i) E(F_p) lattice scatter
export const EllipticCurveLatticeSvg: React.FC<{
  p: number;
  points: EcPoint[];
  generator: EcPoint;
  publicKey: EcPoint;
  subgroup: AffinePoint[];
  onPickMultiple?: (k: number) => void;
}> = ({ p, points, generator, publicKey, subgroup, onPickMultiple }) => {
  const [hover, setHover] = useState<{ x: number; y: number } | null>(null);
  const vb = 440;
  const padL = 34;
  const padR = 12;
  const padT = 12;
  const padB = 30;
  const pw = vb - padL - padR;
  const ph = vb - padT - padB;
  const cell = pw / Math.max(1, p);
  const toX = (x: number) => padL + (x + 0.5) * cell;
  const toY = (y: number) => padT + ph - (y + 0.5) * (ph / Math.max(1, p));
  const dotR = Math.max(2.4, Math.min(6.5, cell * 0.3));

  const indexOf = useMemo(() => {
    const map = new Map<string, number>();
    subgroup.forEach((pt, k) => map.set(pointKey(pt), k));
    return map;
  }, [subgroup]);

  const orbit = subgroup
    .slice(1)
    .filter((pt): pt is { x: number; y: number } => pt !== null)
    .map((pt) => `${toX(pt.x).toFixed(1)},${toY(pt.y).toFixed(1)}`)
    .join(" ");

  const tickStep = p <= 13 ? 1 : p <= 31 ? 5 : 10;
  const ticks = Array.from({ length: Math.floor((p - 1) / tickStep) + 1 }, (_, i) => i * tickStep);
  const isG = (pt: EcPoint) => generator.x === pt.x && generator.y === pt.y;
  const isQ = (pt: EcPoint) => publicKey.x === pt.x && publicKey.y === pt.y;
  const hoverK = hover ? indexOf.get(`${hover.x},${hover.y}`) : undefined;

  return (
    <div style={{ position: "relative", width: "100%" }}>
      <svg viewBox={`0 0 ${vb} ${vb}`} style={svgFrame} onMouseLeave={() => setHover(null)} role="img" aria-label="有限域椭圆曲线点阵散点图">
        {p <= 47 &&
          Array.from({ length: p + 1 }, (_, i) => (
            <g key={`g${i}`}>
              <line x1={padL + i * cell} y1={padT} x2={padL + i * cell} y2={padT + ph} stroke="var(--chart-grid)" strokeWidth={i % tickStep === 0 ? 0.9 : 0.4} />
              <line x1={padL} y1={padT + i * (ph / p)} x2={padL + pw} y2={padT + i * (ph / p)} stroke="var(--chart-grid)" strokeWidth={i % tickStep === 0 ? 0.9 : 0.4} />
            </g>
          ))}
        {/* y ↔ p − y mirror axis */}
        <line x1={padL} y1={padT + ph / 2} x2={padL + pw} y2={padT + ph / 2} stroke="var(--text-muted)" strokeDasharray="3 4" strokeWidth={0.8} opacity={0.6} />
        {ticks.map((t) => (
          <g key={`t${t}`}>
            <text x={toX(t)} y={padT + ph + 13} textAnchor="middle" fontSize={9.5} fontFamily="var(--font-mono)" fill="var(--chart-axis)">{t}</text>
            <text x={padL - 6} y={toY(t) + 3} textAnchor="end" fontSize={9.5} fontFamily="var(--font-mono)" fill="var(--chart-axis)">{t}</text>
          </g>
        ))}
        <text x={padL + pw / 2} y={vb - 4} textAnchor="middle" fontSize={10.5} fill="var(--text-secondary)">x ∈ F_{p}</text>

        {orbit && <polyline points={orbit} fill="none" stroke="var(--accent)" strokeWidth={0.9} strokeOpacity={0.35} strokeDasharray="2 3" />}

        {points.map((pt) => {
          if (pt.x === null || pt.y === null) return null;
          const k = indexOf.get(`${pt.x},${pt.y}`);
          const inSub = k !== undefined;
          const g = isG(pt);
          const q = isQ(pt);
          const hov = hover?.x === pt.x && hover?.y === pt.y;
          return (
            <g
              key={`${pt.x},${pt.y}`}
              style={{ cursor: inSub && onPickMultiple ? "pointer" : "default" }}
              onMouseEnter={() => setHover({ x: pt.x as number, y: pt.y as number })}
              onClick={() => {
                if (k !== undefined && k > 0 && onPickMultiple) onPickMultiple(k);
              }}
            >
              <circle cx={toX(pt.x)} cy={toY(pt.y)} r={dotR + 5} fill="transparent" />
              <circle
                cx={toX(pt.x)}
                cy={toY(pt.y)}
                r={hov ? dotR + 1.6 : dotR}
                fill={g ? "var(--accent)" : q ? "var(--rose)" : inSub ? "var(--accent-bright)" : "var(--text-muted)"}
                fillOpacity={g || q ? 1 : inSub ? 0.55 : 0.4}
                stroke={hov ? "var(--text-primary)" : "none"}
                strokeWidth={1.2}
              />
              {(g || q) && (
                <>
                  <circle cx={toX(pt.x)} cy={toY(pt.y)} r={dotR + 4.5} fill="none" stroke={g ? "var(--accent)" : "var(--rose)"} strokeWidth={1.4} />
                  <text
                    x={toX(pt.x) + dotR + 6}
                    y={toY(pt.y) - dotR - 3}
                    fontSize={11}
                    fontWeight={700}
                    fontFamily="var(--font-mono)"
                    fill={g ? "var(--accent-bright)" : "var(--rose)"}
                  >
                    {g && q ? "G = Q" : g ? "G" : "Q = dG"}
                  </text>
                </>
              )}
            </g>
          );
        })}
      </svg>
      {hover && (
        <HoverPill>
          <span>({hover.x}, {hover.y})</span>
          {hoverK !== undefined ? (
            <span style={{ color: "var(--accent-bright)" }}>= {hoverK}·G{onPickMultiple && hoverK > 0 ? " · 点击设为 Q" : ""}</span>
          ) : (
            <span style={{ color: "var(--text-muted)" }}>∉ ⟨G⟩ (陪集点)</span>
          )}
        </HoverPill>
      )}
    </div>
  );
};

// ------------------------------------------------------------------ (ii) 2D inverse-QFT heatmap
export type RidgeConvention = "k2_eq_dk1" | "k1_plus_dk2";

export function ridgeHolds(conv: RidgeConvention, j1: number, j2: number, d: number, r: number, M: number): boolean {
  if (r <= 0) return false;
  const k1 = Math.round((r * j1) / M) % r;
  const k2 = Math.round((r * j2) / M) % r;
  return conv === "k2_eq_dk1" ? (k2 - d * k1) % r === 0 : (k1 + d * k2) % r === 0;
}

export const QftInterferenceHeatmapSvg: React.FC<{
  matrix: number[][];
  r: number;
  d: number;
  peaks: EcdlpShorPeak[];
  convention: RidgeConvention;
  showRidge: boolean;
}> = ({ matrix, r, d, peaks, convention, showRidge }) => {
  const [hover, setHover] = useState<{ j1: number; j2: number } | null>(null);
  const M = matrix.length;
  if (M === 0) {
    return <div style={{ height: 300, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 12 }}>暂无干涉矩阵</div>;
  }
  const vbW = 512;
  const vbH = 440;
  const padL = 34;
  const padT = 12;
  const padB = 30;
  const cbW = 12;
  const ph = vbH - padT - padB;
  const pw = ph;
  const c = pw / M;
  const maxV = Math.max(1e-12, ...matrix.flat());
  const peakMap = new Map(peaks.map((pk) => [`${pk.j1},${pk.j2}`, pk]));
  const tickStep = M <= 8 ? 1 : M <= 16 ? 2 : 4;
  const gradId = "qv-qft-cb";
  const hv = hover ? matrix[hover.j1]?.[hover.j2] ?? 0 : 0;
  const hk1 = hover ? Math.round((r * hover.j1) / M) % r : 0;
  const hk2 = hover ? Math.round((r * hover.j2) / M) % r : 0;

  return (
    <div style={{ position: "relative", width: "100%" }}>
      <svg viewBox={`0 0 ${vbW} ${vbH}`} style={svgFrame} onMouseLeave={() => setHover(null)} role="img" aria-label="二维逆量子傅里叶变换干涉热图">
        <defs>
          <linearGradient id={gradId} x1="0" y1="1" x2="0" y2="0">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity={0.03} />
            <stop offset="70%" stopColor="var(--accent)" stopOpacity={0.75} />
            <stop offset="100%" stopColor="var(--amber)" stopOpacity={1} />
          </linearGradient>
        </defs>
        {matrix.map((row, j1) =>
          row.map((v, j2) => {
            const t = Math.pow(v / maxV, 0.55);
            const x = padL + j1 * c;
            const y = padT + ph - (j2 + 1) * c;
            const ridge = showRidge && ridgeHolds(convention, j1, j2, d, r, M);
            return (
              <g key={`${j1}-${j2}`} onMouseEnter={() => setHover({ j1, j2 })}>
                <rect x={x} y={y} width={c + 0.4} height={c + 0.4} fill={t > 0.86 ? "var(--amber)" : "var(--accent)"} fillOpacity={t > 0.86 ? 0.55 + 0.45 * t : 0.04 + 0.9 * t} />
                {ridge && <rect x={x + 0.8} y={y + 0.8} width={c - 1.6} height={c - 1.6} fill="none" stroke="var(--emerald)" strokeWidth={M > 16 ? 0.7 : 1.1} strokeOpacity={0.75} />}
              </g>
            );
          })
        )}
        <rect x={padL} y={padT} width={pw} height={ph} fill="none" stroke="var(--border-strong)" />
        {hover && <rect x={padL + hover.j1 * c} y={padT + ph - (hover.j2 + 1) * c} width={c} height={c} fill="none" stroke="var(--text-primary)" strokeWidth={1.5} pointerEvents="none" />}
        {peaks.slice(0, 8).map((pk) => {
          if (pk.j1 >= M || pk.j2 >= M) return null;
          return (
            <circle
              key={`pk-${pk.j1}-${pk.j2}`}
              cx={padL + (pk.j1 + 0.5) * c}
              cy={padT + ph - (pk.j2 + 0.5) * c}
              r={Math.max(1.6, c * 0.16)}
              fill={pk.valid_key ? "var(--emerald)" : "var(--rose)"}
              stroke="var(--chart-surface)"
              strokeWidth={0.8}
              pointerEvents="none"
            />
          );
        })}
        {Array.from({ length: M }, (_, i) => i)
          .filter((i) => i % tickStep === 0)
          .map((i) => (
            <g key={`ax${i}`}>
              <text x={padL + (i + 0.5) * c} y={padT + ph + 12} textAnchor="middle" fontSize={9} fontFamily="var(--font-mono)" fill="var(--chart-axis)">{i}</text>
              <text x={padL - 5} y={padT + ph - (i + 0.5) * c + 3} textAnchor="end" fontSize={9} fontFamily="var(--font-mono)" fill="var(--chart-axis)">{i}</text>
            </g>
          ))}
        <text x={padL + pw / 2} y={vbH - 4} textAnchor="middle" fontSize={10.5} fill="var(--text-secondary)">j₁ (寄存器 a 的逆 QFT 频率)</text>
        <text x={11} y={padT + ph / 2} textAnchor="middle" fontSize={10.5} fill="var(--text-secondary)" transform={`rotate(-90 11 ${padT + ph / 2})`}>j₂</text>
        {/* colourbar */}
        <rect x={padL + pw + 14} y={padT} width={cbW} height={ph} fill={`url(#${gradId})`} stroke="var(--border-hairline)" />
        <text x={padL + pw + 14 + cbW + 4} y={padT + 9} fontSize={9.5} fontFamily="var(--font-mono)" fill="var(--chart-axis)">{fmtProb(maxV, 1)}</text>
        <text x={padL + pw + 14 + cbW + 4} y={padT + ph} fontSize={9.5} fontFamily="var(--font-mono)" fill="var(--chart-axis)">0</text>
        <text x={padL + pw + 14 + cbW + 4} y={padT + ph / 2} fontSize={9.5} fontFamily="var(--font-mono)" fill="var(--chart-axis)">P(j₁,j₂)</text>
      </svg>
      {hover && (
        <HoverPill>
          <span>(j₁, j₂) = ({hover.j1}, {hover.j2})</span>
          <span style={{ color: "var(--amber)" }}>P = {fmtProb(hv, 3)}</span>
          <span>k = ({hk1}, {hk2})</span>
          {peakMap.get(`${hover.j1},${hover.j2}`)?.candidate_d !== undefined && (
            <span style={{ color: peakMap.get(`${hover.j1},${hover.j2}`)?.valid_key ? "var(--emerald)" : "var(--rose)" }}>
              d̂ = {peakMap.get(`${hover.j1},${hover.j2}`)?.candidate_d ?? "—"}
            </span>
          )}
        </HoverPill>
      )}
    </div>
  );
};

// ------------------------------------------------------------------ Grover oscillation curve
export const GroverOscillationSvg: React.FC<{
  trajectory: GroverPowTrajectoryPoint[];
  optimal: number;
  classicalSingle: number;
}> = ({ trajectory, optimal, classicalSingle }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  if (trajectory.length < 2) {
    return <div style={{ height: 260, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 12 }}>暂无 Grover 轨迹</div>;
  }
  const vbW = 640;
  const vbH = 300;
  const padL = 46;
  const padR = 18;
  const padT = 30;
  const padB = 36;
  const pw = vbW - padL - padR;
  const ph = vbH - padT - padB;
  const kMax = trajectory[trajectory.length - 1].iteration || trajectory.length - 1;
  const toX = (k: number) => padL + (k / Math.max(1, kMax)) * pw;
  const toY = (v: number) => padT + (1 - Math.max(0, Math.min(1, v))) * ph;
  const qPts = trajectory.map((t) => `${toX(t.iteration).toFixed(1)},${toY(t.target_probability).toFixed(1)}`).join(" ");
  const cPts = trajectory.map((t) => `${toX(t.iteration).toFixed(1)},${toY(t.classical_cumulative_prob).toFixed(1)}`).join(" ");
  const area = `${toX(trajectory[0].iteration)},${toY(0)} ${qPts} ${toX(kMax)},${toY(0)}`;

  // over-rotation band: from the optimal iteration to the next local minimum
  const optIdx = trajectory.findIndex((t) => t.iteration === optimal);
  let endIdx = optIdx;
  if (optIdx >= 0) {
    while (endIdx + 1 < trajectory.length && trajectory[endIdx + 1].target_probability <= trajectory[endIdx].target_probability + 1e-12) endIdx++;
  }
  const xTickStep = kMax <= 12 ? 1 : kMax <= 30 ? 4 : kMax <= 80 ? 10 : 25;

  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * vbW;
    const k = Math.round(((relX - padL) / pw) * kMax);
    const idx = trajectory.findIndex((t) => t.iteration === Math.max(0, Math.min(kMax, k)));
    setHoverIdx(idx >= 0 ? idx : null);
  };
  const ht = hoverIdx !== null ? trajectory[hoverIdx] : null;

  return (
    <div style={{ position: "relative", width: "100%" }}>
      <svg viewBox={`0 0 ${vbW} ${vbH}`} style={{ ...svgFrame, cursor: "crosshair" }} onMouseMove={onMove} onMouseLeave={() => setHoverIdx(null)} role="img" aria-label="Grover 振幅放大振荡曲线">
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <g key={f}>
            <line x1={padL} y1={toY(f)} x2={vbW - padR} y2={toY(f)} stroke="var(--chart-grid)" />
            <text x={padL - 7} y={toY(f) + 3.5} textAnchor="end" fontSize={10} fontFamily="var(--font-mono)" fill="var(--chart-axis)">{(f * 100).toFixed(0)}%</text>
          </g>
        ))}
        {trajectory
          .filter((t) => t.iteration % xTickStep === 0)
          .map((t) => (
            <text key={t.iteration} x={toX(t.iteration)} y={padT + ph + 14} textAnchor="middle" fontSize={10} fontFamily="var(--font-mono)" fill="var(--chart-axis)">{t.iteration}</text>
          ))}
        {optIdx >= 0 && endIdx > optIdx && (
          <g>
            <rect x={toX(optimal)} y={padT} width={toX(trajectory[endIdx].iteration) - toX(optimal)} height={ph} fill="var(--rose-soft)" />
            <text x={(toX(optimal) + toX(trajectory[endIdx].iteration)) / 2} y={padT + ph - 6} textAnchor="middle" fontSize={10} fill="var(--rose)">过旋转衰减区</text>
          </g>
        )}
        <polygon points={area} fill="var(--accent-soft)" />
        <polyline points={cPts} fill="none" stroke="var(--amber)" strokeWidth={1.8} strokeDasharray="5 4" />
        <polyline points={qPts} fill="none" stroke="var(--accent)" strokeWidth={2.2} />
        {classicalSingle > 0 && classicalSingle < 1 && (
          <line x1={padL} y1={toY(classicalSingle)} x2={vbW - padR} y2={toY(classicalSingle)} stroke="var(--text-muted)" strokeDasharray="2 3" strokeWidth={0.8} />
        )}
        {optimal >= 0 && optimal <= kMax && (
          <g>
            <line x1={toX(optimal)} y1={padT} x2={toX(optimal)} y2={padT + ph} stroke="var(--emerald)" strokeWidth={1.4} strokeDasharray="4 3" />
            <text x={toX(optimal) + (toX(optimal) > vbW * 0.7 ? -6 : 6)} y={padT + 12} textAnchor={toX(optimal) > vbW * 0.7 ? "end" : "start"} fontSize={10.5} fontFamily="var(--font-mono)" fill="var(--emerald)">
              k* = ⌊π/4·√(N/M)⌋ = {optimal}
            </text>
          </g>
        )}
        {trajectory.length <= 64 &&
          trajectory.map((t, i) => <circle key={t.iteration} cx={toX(t.iteration)} cy={toY(t.target_probability)} r={hoverIdx === i ? 4.2 : 2.4} fill="var(--accent)" />)}
        {ht && <line x1={toX(ht.iteration)} y1={padT} x2={toX(ht.iteration)} y2={padT + ph} stroke="var(--text-muted)" strokeDasharray="3 3" />}
        <g transform={`translate(${padL}, 16)`} fontSize={10.5} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
          <line x1={0} y1={-3.5} x2={16} y2={-3.5} stroke="var(--accent)" strokeWidth={2.2} />
          <text x={20} y={0}>Grover P(k) = sin²((2k+1)θ)</text>
          <line x1={228} y1={-3.5} x2={244} y2={-3.5} stroke="var(--amber)" strokeWidth={2} strokeDasharray="4 2" />
          <text x={248} y={0}>经典 k 次查询累计命中率</text>
        </g>
        <text x={padL + pw / 2} y={vbH - 5} textAnchor="middle" fontSize={11} fill="var(--text-secondary)">Grover 迭代次数 k (= Oracle 查询次数)</text>
      </svg>
      {ht && (
        <HoverPill>
          <span>k = {ht.iteration}</span>
          <span style={{ color: "var(--accent-bright)" }}>量子 {fmtProb(ht.target_probability, 2)}</span>
          <span style={{ color: "var(--amber)" }}>经典 {fmtProb(ht.classical_cumulative_prob, 2)}</span>
        </HoverPill>
      )}
    </div>
  );
};

// ------------------------------------------------------------------ log helpers
const decadeTicks = (lo: number, hi: number) => {
  const out: number[] = [];
  for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++) out.push(Math.pow(10, e));
  return out;
};
const decadeLabel = (v: number) => `1e${Math.round(Math.log10(v))}`;
const halo = { stroke: "var(--chart-surface)", strokeWidth: 3.2, paintOrder: "stroke" as const, strokeLinejoin: "round" as const };

// ------------------------------------------------------------------ FTQC dual-axis comparison
export const FtqcDualAxisSvg: React.FC<{
  architectures: FtqcArchitectureEstimate[];
  mempoolSec: number;
  congestionSec: number;
}> = ({ architectures, mempoolSec, congestionSec }) => {
  const [hover, setHover] = useState<number | null>(null);
  if (architectures.length === 0) {
    return <div style={{ height: 300, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 12 }}>暂无 FTQC 架构估算</div>;
  }
  const vbW = 640;
  const vbH = 320;
  const padL = 58;
  const padR = 62;
  const padT = 34;
  const padB = 46;
  const pw = vbW - padL - padR;
  const ph = vbH - padT - padB;

  const qv = architectures.map((a) => Math.max(1, a.physical_qubits));
  const qLo = Math.pow(10, Math.floor(Math.log10(Math.min(...qv) / 3)));
  const qHi = Math.pow(10, Math.ceil(Math.log10(Math.max(...qv) * 1.5)));
  const tv = architectures.map((a) => Math.max(1e-3, a.break_time_sec));
  const tLo = Math.pow(10, Math.floor(Math.log10(Math.min(...tv, mempoolSec) / 3)));
  const tHi = Math.pow(10, Math.ceil(Math.log10(Math.max(...tv, congestionSec) * 3)));
  const yQ = (v: number) => padT + (1 - (Math.log10(v) - Math.log10(qLo)) / (Math.log10(qHi) - Math.log10(qLo))) * ph;
  const yT = (v: number) => padT + (1 - (Math.log10(Math.max(tLo, v)) - Math.log10(tLo)) / (Math.log10(tHi) - Math.log10(tLo))) * ph;
  const slot = pw / architectures.length;
  const bw = Math.min(54, slot * 0.42);
  const ha = hover !== null ? architectures[hover] : null;

  return (
    <div style={{ position: "relative", width: "100%" }}>
      <svg viewBox={`0 0 ${vbW} ${vbH}`} style={svgFrame} onMouseLeave={() => setHover(null)} role="img" aria-label="四种容错架构物理比特与破解耗时双轴对比">
        {decadeTicks(qLo, qHi).map((v) => (
          <g key={`q${v}`}>
            <line x1={padL} y1={yQ(v)} x2={vbW - padR} y2={yQ(v)} stroke="var(--chart-grid)" />
            <text x={padL - 7} y={yQ(v) + 3.5} textAnchor="end" fontSize={10} fontFamily="var(--font-mono)" fill="var(--accent-bright)">{fmtCount(v)}</text>
          </g>
        ))}
        {decadeTicks(tLo, tHi).map((v) => (
          <text key={`t${v}`} x={vbW - padR + 7} y={yT(v) + 3.5} fontSize={10} fontFamily="var(--font-mono)" fill="var(--rose)">{fmtSeconds(v)}</text>
        ))}
        <text x={13} y={padT + ph / 2} textAnchor="middle" fontSize={10.5} fill="var(--accent-bright)" transform={`rotate(-90 13 ${padT + ph / 2})`}>物理量子比特 (柱, log)</text>
        <text x={vbW - 10} y={padT + ph / 2} textAnchor="middle" fontSize={10.5} fill="var(--rose)" transform={`rotate(90 ${vbW - 10} ${padT + ph / 2})`}>secp256k1 破解耗时 s (菱形, log)</text>

        {architectures.map((a, i) => {
          const cx = padL + slot * (i + 0.5);
          const y = yQ(Math.max(qLo, a.physical_qubits));
          const ty = yT(a.break_time_sec);
          const hit = a.breaks_mempool_600s;
          return (
            <g key={a.arch_id || i} onMouseEnter={() => setHover(i)}>
              <rect x={cx - slot / 2} y={padT} width={slot} height={ph} fill={hover === i ? "var(--bg-hover)" : "transparent"} />
              <rect x={cx - bw / 2} y={y} width={bw} height={padT + ph - y} rx={3} fill="var(--accent)" fillOpacity={hover === i ? 0.95 : 0.72} />
              <text x={cx} y={padT + ph - 7} textAnchor="middle" fontSize={9.5} fontWeight={600} fontFamily="var(--font-mono)" fill="var(--accent-fg)">{fmtCount(a.physical_qubits)}</text>
              <path d={`M ${cx} ${ty - 7} L ${cx + 7} ${ty} L ${cx} ${ty + 7} L ${cx - 7} ${ty} Z`} fill={hit ? "var(--rose)" : "var(--emerald)"} stroke="var(--chart-surface)" strokeWidth={1.2} />
              <text x={cx + 10} y={ty + 3.5} fontSize={10} fontWeight={600} fontFamily="var(--font-mono)" fill={hit ? "var(--rose)" : "var(--emerald)"} {...halo}>{fmtSeconds(a.break_time_sec)}</text>
              <text x={cx} y={padT + ph + 14} textAnchor="middle" fontSize={10} fill="var(--text-primary)">{a.arch_name.length > 22 ? `${a.arch_name.slice(0, 21)}..` : a.arch_name}</text>
              <text x={cx} y={padT + ph + 27} textAnchor="middle" fontSize={9.5} fontFamily="var(--font-mono)" fill="var(--text-muted)">d = {a.code_distance_d}</text>
            </g>
          );
        })}

        {[
          { v: mempoolSec, label: `${mempoolSec}s 比特币 10 分钟出块内存池抢跑阈值`, color: "var(--amber)" },
          { v: congestionSec, label: `${congestionSec}s 拥堵窗口`, color: "var(--rose)" },
        ].map((ref) => (
          <g key={ref.v} pointerEvents="none">
            <line x1={padL} y1={yT(ref.v)} x2={vbW - padR} y2={yT(ref.v)} stroke={ref.color} strokeWidth={1.3} strokeDasharray="6 4" />
            <text x={vbW - padR - 4} y={yT(ref.v) - 4} textAnchor="end" fontSize={10} fontFamily="var(--font-mono)" fill={ref.color} {...halo}>{ref.label}</text>
          </g>
        ))}
        <g transform={`translate(${padL}, 18)`} fontSize={10.5} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
          <rect x={0} y={-9} width={10} height={10} rx={2} fill="var(--accent)" />
          <text x={14} y={0}>物理比特</text>
          <path d="M 88 -9 L 94 -4 L 88 1 L 82 -4 Z" fill="var(--rose)" />
          <text x={98} y={0}>≤ 600s 可抢跑</text>
          <path d="M 196 -9 L 202 -4 L 196 1 L 190 -4 Z" fill="var(--emerald)" />
          <text x={206} y={0}>&gt; 600s 无法抢跑</text>
        </g>
      </svg>
      {ha && (
        <HoverPill>
          <span>{ha.arch_name}</span>
          <span>逻辑比特 {fmtCount(ha.logical_qubits)}</span>
          <span>Toffoli {ha.toffoli_gates.toExponential(2)}</span>
          <span>工厂 ×{ha.t_factories}</span>
          <span style={{ color: ha.breaks_mempool_600s ? "var(--rose)" : "var(--emerald)" }}>{fmtSeconds(ha.break_time_sec)}</span>
        </HoverPill>
      )}
    </div>
  );
};

// ------------------------------------------------------------------ log–log timeline vs physical error rate
export const LogLogTimelineSvg: React.FC<{
  xs: number[];
  series: Array<{ label: string; values: number[]; color: string; dashed?: boolean }>;
  refLines?: Array<{ value: number; label: string; color: string }>;
  markerX?: number;
  xLabel: string;
  yLabel: string;
  yFormatter: (v: number) => string;
  yTickFormatter?: (v: number) => string;
}> = ({ xs, series, refLines = [], markerX, xLabel, yLabel, yFormatter, yTickFormatter }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const valid = xs.length > 1 && series.some((s) => s.values.some((v) => v > 0));
  if (!valid) return <div style={{ height: 260, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 12 }}>暂无演化曲线</div>;
  const vbW = 640;
  const vbH = 290;
  const padL = 56;
  const padR = 20;
  const padT = 30;
  const padB = 38;
  const pw = vbW - padL - padR;
  const ph = vbH - padT - padB;
  const allY = series.flatMap((s) => s.values).filter((v) => v > 0).concat(refLines.map((r) => r.value));
  const yLo = Math.pow(10, Math.floor(Math.log10(Math.min(...allY))));
  const yHi = Math.pow(10, Math.ceil(Math.log10(Math.max(...allY))));
  const xLo = Math.min(...xs);
  const xHi = Math.max(...xs);
  const toX = (v: number) => padL + ((Math.log10(v) - Math.log10(xLo)) / Math.max(1e-9, Math.log10(xHi) - Math.log10(xLo))) * pw;
  const toY = (v: number) => padT + (1 - (Math.log10(Math.max(yLo, v)) - Math.log10(yLo)) / Math.max(1e-9, Math.log10(yHi) - Math.log10(yLo))) * ph;
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * vbW;
    let best = 0;
    let bd = Infinity;
    xs.forEach((x, i) => {
      const dd = Math.abs(toX(x) - relX);
      if (dd < bd) {
        bd = dd;
        best = i;
      }
    });
    setHoverIdx(best);
  };
  const xt: number[] = [];
  for (let e = Math.floor(Math.log10(xLo)); e <= Math.ceil(Math.log10(xHi)); e++) {
    [1, 2, 5].forEach((mm) => {
      const v = mm * Math.pow(10, e);
      if (v >= xLo * 0.999 && v <= xHi * 1.001) xt.push(v);
    });
  }
  const xLabelOf = (v: number) => {
    const e = Math.floor(Math.log10(v) + 1e-9);
    return `${Math.round(v / Math.pow(10, e))}e${e}`;
  };

  return (
    <div style={{ position: "relative", width: "100%" }}>
      <svg viewBox={`0 0 ${vbW} ${vbH}`} style={{ ...svgFrame, cursor: "crosshair" }} onMouseMove={onMove} onMouseLeave={() => setHoverIdx(null)} role="img" aria-label={yLabel}>
        {decadeTicks(yLo, yHi).map((v) => (
          <g key={v}>
            <line x1={padL} y1={toY(v)} x2={vbW - padR} y2={toY(v)} stroke="var(--chart-grid)" />
            <text x={padL - 7} y={toY(v) + 3.5} textAnchor="end" fontSize={10} fontFamily="var(--font-mono)" fill="var(--chart-axis)">{(yTickFormatter ?? decadeLabel)(v)}</text>
          </g>
        ))}
        {xt.map((v) => (
          <g key={`x${v}`}>
            <line x1={toX(v)} y1={padT} x2={toX(v)} y2={padT + ph} stroke="var(--chart-grid)" />
            <text x={toX(v)} y={padT + ph + 14} textAnchor="middle" fontSize={10} fontFamily="var(--font-mono)" fill="var(--chart-axis)">{xLabelOf(v)}</text>
          </g>
        ))}
        {refLines.map((r) => (
          <g key={r.label}>
            <line x1={padL} y1={toY(r.value)} x2={vbW - padR} y2={toY(r.value)} stroke={r.color} strokeDasharray="6 4" strokeWidth={1.2} />
            <text x={vbW - padR - 4} y={toY(r.value) - 4} textAnchor="end" fontSize={10} fontFamily="var(--font-mono)" fill={r.color} {...halo}>{r.label}</text>
          </g>
        ))}
        {markerX !== undefined && markerX >= xLo && markerX <= xHi && (
          <g>
            <line x1={toX(markerX)} y1={padT} x2={toX(markerX)} y2={padT + ph} stroke="var(--text-secondary)" strokeWidth={1.2} />
            <text x={toX(markerX) + 5} y={padT + ph - 6} fontSize={10} fontFamily="var(--font-mono)" fill="var(--text-secondary)">当前 p = {markerX.toExponential(1)}</text>
          </g>
        )}
        {series.map((s) => (
          <g key={s.label}>
            <polyline
              fill="none"
              stroke={s.color}
              strokeWidth={2.1}
              strokeDasharray={s.dashed ? "5 4" : undefined}
              points={s.values.map((v, i) => (v > 0 ? `${toX(xs[i]).toFixed(1)},${toY(v).toFixed(1)}` : "")).filter(Boolean).join(" ")}
            />
            {s.values.map((v, i) => (v > 0 ? <circle key={i} cx={toX(xs[i])} cy={toY(v)} r={hoverIdx === i ? 4 : 2.3} fill={s.color} /> : null))}
          </g>
        ))}
        <g transform={`translate(${padL}, 17)`} fontSize={10.5} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
          {series.map((s, i) => (
            <g key={s.label} transform={`translate(${i * 200}, 0)`}>
              <line x1={0} y1={-3.5} x2={16} y2={-3.5} stroke={s.color} strokeWidth={2.2} strokeDasharray={s.dashed ? "4 2" : undefined} />
              <text x={20} y={0}>{s.label}</text>
            </g>
          ))}
        </g>
        <text x={padL + pw / 2} y={vbH - 5} textAnchor="middle" fontSize={11} fill="var(--text-secondary)">{xLabel}</text>
        <text x={13} y={padT + ph / 2} textAnchor="middle" fontSize={10.5} fill="var(--text-secondary)" transform={`rotate(-90 13 ${padT + ph / 2})`}>{yLabel}</text>
      </svg>
      {hoverIdx !== null && (
        <HoverPill>
          <span>p = {xs[hoverIdx].toExponential(2)}</span>
          {series.map((s) => (
            <span key={s.label} style={{ color: s.color }}>{s.label.split(" ")[0]} {yFormatter(s.values[hoverIdx])}</span>
          ))}
        </HoverPill>
      )}
    </div>
  );
};
