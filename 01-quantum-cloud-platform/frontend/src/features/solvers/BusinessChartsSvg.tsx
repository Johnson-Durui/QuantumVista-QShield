import React, { useState } from "react";
import {
  BusinessMaxCutResponse,
  BusinessPortfolioResponse,
  BusinessRoutingResponse,
} from "../../types/cloud";

export const EfficientFrontierSvg: React.FC<{
  points: BusinessPortfolioResponse["efficient_frontier"];
  height?: number;
}> = ({ points, height = 225 }) => {
  const [hovered, setHovered] = useState<number | null>(null);

  if (points.length === 0) {
    return (
      <div style={{ height, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 12 }}>
        暂无有效前沿数据点
      </div>
    );
  }

  const vbW = 560;
  const vbH = Math.max(200, height);
  const padL = 62;
  const padR = 24;
  const padT = 28;
  const padB = 38;
  const pw = vbW - padL - padR;
  const ph = vbH - padT - padB;

  const risks = points.map((p) => p.risk);
  const rets = points.map((p) => p.expected_return);
  const minX = Math.min(...risks);
  const maxX = Math.max(...risks);
  const minY = Math.min(...rets);
  const maxY = Math.max(...rets);
  const spanX = Math.max(1e-4, maxX - minX);
  const spanY = Math.max(1e-4, maxY - minY);
  const loX = minX - spanX * 0.12;
  const hiX = maxX + spanX * 0.12;
  const loY = minY - spanY * 0.14;
  const hiY = maxY + spanY * 0.14;

  const toX = (r: number) => padL + ((r - loX) / Math.max(1e-6, hiX - loX)) * pw;
  const toY = (y: number) => padT + (1 - (y - loY) / Math.max(1e-6, hiY - loY)) * ph;

  // Sort by risk ascending and keep upper efficient envelope for connecting curve
  const sorted = [...points].sort((a, b) => a.risk - b.risk);
  const envelope: typeof sorted = [];
  let bestRet = -Infinity;
  for (const pt of sorted) {
    if (pt.expected_return >= bestRet - 1e-6) {
      envelope.push(pt);
      bestRet = Math.max(bestRet, pt.expected_return);
    }
  }
  const curvePts = envelope.map((p) => `${toX(p.risk).toFixed(1)},${toY(p.expected_return).toFixed(1)}`).join(" ");
  const activePt = hovered !== null ? points[hovered] : null;

  return (
    <div style={{ position: "relative", width: "100%" }}>
      <svg
        viewBox={`0 0 ${vbW} ${vbH}`}
        style={{
          width: "100%",
          height,
          display: "block",
          borderRadius: "var(--radius-sm)",
          background: "var(--chart-surface)",
          border: "1px solid var(--border-hairline)",
        }}
      >
        {[0, 0.25, 0.5, 0.75, 1].map((f) => {
          const y = padT + ph * (1 - f);
          const v = loY + (hiY - loY) * f;
          return (
            <g key={f}>
              <line x1={padL} y1={y} x2={vbW - padR} y2={y} stroke="var(--chart-grid)" strokeWidth={1} />
              <text x={padL - 8} y={y + 3.5} textAnchor="end" fontSize={10} fontFamily="var(--font-mono)" fill="var(--chart-axis)">
                {(v * 100).toFixed(1)}%
              </text>
            </g>
          );
        })}

        {[0, 0.33, 0.67, 1].map((f) => {
          const x = padL + pw * f;
          const v = loX + (hiX - loX) * f;
          return (
            <text key={f} x={x} y={padT + ph + 15} textAnchor="middle" fontSize={10} fontFamily="var(--font-mono)" fill="var(--chart-axis)">
              {(v * 100).toFixed(1)}%
            </text>
          );
        })}

        {envelope.length > 1 && (
          <polyline fill="none" stroke="var(--accent-bright)" strokeWidth={2} strokeDasharray="5 3" points={curvePts} />
        )}

        {points.map((pt, idx) => {
          const cx = toX(pt.risk);
          const cy = toY(pt.expected_return);
          const sel = pt.is_selected;
          const opt = pt.is_exact_optimal;
          return (
            <g
              key={idx}
              style={{ cursor: "pointer" }}
              onMouseEnter={() => setHovered(idx)}
              onMouseLeave={() => setHovered(null)}
            >
              <title>{`[${pt.symbols.join("+")}] 收益=${(pt.expected_return * 100).toFixed(2)}% | 波动=${(pt.risk * 100).toFixed(2)}% | Sharpe=${pt.sharpe_ratio.toFixed(3)}`}</title>
              {(sel || opt) && (
                <circle cx={cx} cy={cy} r={10} fill={sel ? "var(--emerald-soft)" : "var(--accent-soft)"} stroke={sel ? "var(--emerald)" : "var(--accent-bright)"} strokeWidth={1.4} />
              )}
              <circle
                cx={cx}
                cy={cy}
                r={sel ? 5.5 : opt ? 5 : hovered === idx ? 5 : 3.6}
                fill={sel ? "var(--emerald)" : opt ? "var(--accent-bright)" : "var(--text-muted)"}
                fillOpacity={sel || opt || hovered === idx ? 0.95 : 0.62}
              />
            </g>
          );
        })}

        {/* Legend */}
        <g transform={`translate(${padL}, 16)`} fontSize={10} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
          <circle cx={4} cy={-3.5} r={4} fill="var(--emerald)" />
          <text x={13} y={0}>QAOA 选中组合</text>
          <circle cx={116} cy={-3.5} r={4} fill="var(--accent-bright)" />
          <text x={125} y={0}>精确最优 / 前沿</text>
          <circle cx={238} cy={-3.5} r={3.5} fill="var(--text-muted)" />
          <text x={247} y={0}>可行候选组合</text>
        </g>

        <text x={padL + pw / 2} y={vbH - 6} textAnchor="middle" fontSize={10.5} fill="var(--text-secondary)">
          组合年化波动率 / 风险 σ (%)
        </text>
        <text
          x={14}
          y={padT + ph / 2}
          textAnchor="middle"
          fontSize={10.5}
          fill="var(--text-secondary)"
          transform={`rotate(-90 14 ${padT + ph / 2})`}
        >
          预期收益 (%)
        </text>
      </svg>

      {activePt && (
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
            pointerEvents: "none",
          }}
        >
          [{activePt.symbols.join("+")}] 收益={(activePt.expected_return * 100).toFixed(1)}% · σ={(activePt.risk * 100).toFixed(1)}% · Sharpe={activePt.sharpe_ratio.toFixed(2)}
        </div>
      )}
    </div>
  );
};

const ROUTE_COLORS = ["var(--accent-bright)", "var(--emerald)", "var(--amber)", "var(--rose)"];

export const VrpRouteMapSvg: React.FC<{
  data: BusinessRoutingResponse;
  height?: number;
}> = ({ data, height = 285 }) => {
  const [hoveredStop, setHoveredStop] = useState<string | null>(null);
  const vbW = 580;
  const vbH = Math.max(250, height);
  const pad = 48;
  const pw = vbW - pad * 2;
  const ph = vbH - pad * 2;

  const minX = data.bounds.min_x;
  const maxX = data.bounds.max_x;
  const minY = data.bounds.min_y;
  const maxY = data.bounds.max_y;
  const spanX = Math.max(1e-3, maxX - minX);
  const spanY = Math.max(1e-3, maxY - minY);
  const loX = minX - spanX * 0.14;
  const hiX = maxX + spanX * 0.14;
  const loY = minY - spanY * 0.16;
  const hiY = maxY + spanY * 0.16;

  const toX = (x: number) => pad + ((x - loX) / Math.max(1e-6, hiX - loX)) * pw;
  const toY = (y: number) => pad + (1 - (y - loY) / Math.max(1e-6, hiY - loY)) * ph;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <svg
        viewBox={`0 0 ${vbW} ${vbH}`}
        style={{
          width: "100%",
          height,
          display: "block",
          borderRadius: "var(--radius-sm)",
          background: "var(--chart-surface)",
          border: "1px solid var(--border-hairline)",
        }}
      >
        <defs>
          <pattern id="qv-vrp-grid" width="32" height="32" patternUnits="userSpaceOnUse">
            <path d="M 32 0 L 0 0 0 32" fill="none" stroke="var(--chart-grid)" strokeWidth="0.6" />
          </pattern>
        </defs>
        <rect width={vbW} height={vbH} fill="url(#qv-vrp-grid)" opacity={0.6} />

        {/* Vehicle routes with mid-segment directional chevron */}
        {data.routes.map((route, rIdx) => {
          const color = ROUTE_COLORS[rIdx % ROUTE_COLORS.length];
          const pts = route.coordinates.map(([x, y]) => [toX(x), toY(y)] as [number, number]);
          const polyStr = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
          return (
            <g key={route.vehicle_id}>
              <polyline fill="none" stroke={color} strokeWidth={2.6} strokeOpacity={0.9} points={polyStr} />
              {pts.slice(0, -1).map(([x1, y1], segIdx) => {
                const [x2, y2] = pts[segIdx + 1];
                const mx = (x1 + x2) / 2;
                const my = (y1 + y2) / 2;
                const ang = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
                return (
                  <polygon
                    key={segIdx}
                    points="-5,-3.5 5,0 -5,3.5"
                    fill={color}
                    transform={`translate(${mx.toFixed(1)}, ${my.toFixed(1)}) rotate(${ang.toFixed(1)})`}
                  />
                );
              })}
            </g>
          );
        })}

        {/* Stops & Depot */}
        {data.stops.map((st, idx) => {
          const cx = toX(st.x);
          const cy = toY(st.y);
          const hov = hoveredStop === st.id;
          const color = st.is_depot
            ? "var(--rose)"
            : st.vehicle !== null
            ? ROUTE_COLORS[(st.vehicle - 1) % ROUTE_COLORS.length]
            : "var(--text-secondary)";
          const subLabel = st.is_depot ? `${st.id} (${st.x},${st.y})` : `${st.id} (d=${st.demand})`;
          const pillW = Math.min(118, Math.max(46, subLabel.length * 5.8 + 10));
          return (
            <g
              key={st.id}
              transform={`translate(${cx.toFixed(1)}, ${cy.toFixed(1)})`}
              style={{ cursor: "pointer" }}
              onMouseEnter={() => setHoveredStop(st.id)}
              onMouseLeave={() => setHoveredStop(null)}
            >
              <title>{`${st.id}${st.is_depot ? " (中心仓)" : ` | 车辆 #${st.vehicle ?? "-"} | 需求=${st.demand}`} | (${st.x}, ${st.y})`}</title>
              {st.is_depot ? (
                <>
                  <rect x={-13} y={-13} width={26} height={26} rx={5} fill="var(--bg-surface)" stroke={color} strokeWidth={2.4} />
                  <text y={3.5} textAnchor="middle" fontSize={9.5} fontWeight={700} fontFamily="var(--font-mono)" fill={color}>
                    仓
                  </text>
                </>
              ) : (
                <>
                  {hov && <circle r={18} fill="none" stroke="var(--text-primary)" strokeWidth={1.4} />}
                  <circle r={13} fill="var(--bg-surface)" stroke={color} strokeWidth={2.2} />
                  <text y={3.5} textAnchor="middle" fontSize={9.5} fontWeight={700} fontFamily="var(--font-mono)" fill="var(--text-primary)">
                    #{idx}
                  </text>
                </>
              )}
              <g transform={`translate(0, ${st.is_depot ? 24 : 23})`}>
                <rect
                  x={-pillW / 2}
                  y={-8.5}
                  width={pillW}
                  height={15}
                  rx={3.5}
                  fill="var(--bg-surface)"
                  fillOpacity={0.92}
                  stroke="var(--border-hairline)"
                  strokeWidth={0.8}
                />
                <text y={2} textAnchor="middle" fontSize={9} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
                  {subLabel.length > 18 ? `${subLabel.slice(0, 17)}..` : subLabel}
                </text>
              </g>
            </g>
          );
        })}
      </svg>

      <div className="qv-row" style={{ justifyContent: "space-between", fontSize: 11, color: "var(--text-muted)" }}>
        <div className="qv-row" style={{ gap: 12 }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span className="qv-dot" style={{ background: "var(--rose)" }} /> 中心仓库 ({data.depot.id})
          </span>
          {data.routes.map((r, i) => (
            <span key={r.vehicle_id} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
              <span className="qv-dot" style={{ background: ROUTE_COLORS[i % ROUTE_COLORS.length] }} />
              车辆 #{r.vehicle_id} ({r.distance.toFixed(2)})
            </span>
          ))}
        </div>
        <span className="qv-mono">方向箭头表示配送顺序</span>
      </div>
    </div>
  );
};

export const MaxCutGraphSvg: React.FC<{
  data: BusinessMaxCutResponse;
  height?: number;
}> = ({ data, height = 285 }) => {
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const vbW = 580;
  const vbH = Math.max(255, height);
  const padX = 74;
  const padY = 48;

  const nodePos = new Map<string, { x: number; y: number }>();
  data.nodes.forEach((n) => {
    nodePos.set(n.id, {
      x: padX + n.x * (vbW - padX * 2),
      y: padY + n.y * (vbH - padY * 2),
    });
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <svg
        viewBox={`0 0 ${vbW} ${vbH}`}
        style={{
          width: "100%",
          height,
          display: "block",
          borderRadius: "var(--radius-sm)",
          background: "var(--chart-surface)",
          border: "1px solid var(--border-hairline)",
        }}
      >
        {/* Edges */}
        {data.edges.map((e, idx) => {
          const p1 = nodePos.get(e.u);
          const p2 = nodePos.get(e.v);
          if (!p1 || !p2) return null;
          const mx = (p1.x + p2.x) / 2;
          const my = (p1.y + p2.y) / 2;
          const linkedToSel = selectedNode !== null && (e.u === selectedNode || e.v === selectedNode);
          return (
            <g key={`${e.u}-${e.v}-${idx}`}>
              <title>{`边 (${e.u}, ${e.v}) | 权重=${e.weight} | ${e.is_cut ? "跨分区割边" : "同分区边"}`}</title>
              <line
                x1={p1.x}
                y1={p1.y}
                x2={p2.x}
                y2={p2.y}
                stroke={e.is_cut ? "var(--amber)" : "var(--border-strong)"}
                strokeWidth={e.is_cut ? (linkedToSel ? 3.8 : 2.8) : 1.5}
                strokeDasharray={e.is_cut ? undefined : "5 4"}
                strokeOpacity={e.is_cut ? 0.94 : 0.65}
              />
              <g transform={`translate(${mx.toFixed(1)}, ${my.toFixed(1)})`}>
                <rect
                  x={-16}
                  y={-8}
                  width={32}
                  height={16}
                  rx={4}
                  fill="var(--bg-surface)"
                  stroke={e.is_cut ? "var(--amber)" : "var(--border-hairline)"}
                  strokeWidth={e.is_cut ? 1.1 : 0.8}
                />
                <text
                  textAnchor="middle"
                  y={3.2}
                  fontSize={9}
                  fontWeight={e.is_cut ? 650 : 500}
                  fontFamily="var(--font-mono)"
                  fill={e.is_cut ? "var(--amber)" : "var(--text-muted)"}
                >
                  {e.weight.toFixed(1)}
                </text>
              </g>
            </g>
          );
        })}

        {/* Bipartition Nodes */}
        {data.nodes.map((n) => {
          const pt = nodePos.get(n.id);
          if (!pt) return null;
          const isA = n.partition === "A";
          const col = isA ? "var(--accent-bright)" : "var(--emerald)";
          const sel = selectedNode === n.id;
          const disp = n.id.length > 7 ? `${n.id.slice(0, 6)}..` : n.id;
          const labelSize = disp.length >= 6 ? 8.5 : disp.length >= 5 ? 9.5 : 10.5;
          return (
            <g
              key={n.id}
              transform={`translate(${pt.x.toFixed(1)}, ${pt.y.toFixed(1)})`}
              style={{ cursor: "pointer" }}
              onClick={() => setSelectedNode((prev) => (prev === n.id ? null : n.id))}
            >
              <title>{`节点 ${n.id} | 分区 ${n.partition} (bit=${n.bit})`}</title>
              {sel && <circle r={28} fill="none" stroke="var(--text-primary)" strokeWidth={1.6} />}
              <circle r={23} fill="var(--bg-surface)" stroke={col} strokeWidth={2.5} />
              <text y={-1} textAnchor="middle" fontSize={labelSize} fontWeight={700} fontFamily="var(--font-mono)" fill="var(--text-primary)">
                {disp}
              </text>
              <text y={11} textAnchor="middle" fontSize={8.5} fontWeight={600} fontFamily="var(--font-mono)" fill={col}>
                组 {n.partition}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="qv-row" style={{ justifyContent: "space-between", fontSize: 11, color: "var(--text-muted)" }}>
        <div className="qv-row" style={{ gap: 12 }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span className="qv-dot" style={{ background: "var(--accent-bright)" }} /> 分区 A ({data.set_a.length})
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span className="qv-dot" style={{ background: "var(--emerald)" }} /> 分区 B ({data.set_b.length})
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span className="qv-dot" style={{ background: "var(--amber)" }} /> 跨分区割边 ({data.edges.filter((e) => e.is_cut).length}/{data.edges.length})
          </span>
        </div>
        <span className="qv-mono">点击节点高亮关联割边</span>
      </div>
    </div>
  );
};
