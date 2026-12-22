import React, { useEffect, useRef, useState } from "react";
import { BatchPubResult } from "../../types/cloud";

export const BarHistogramSvg: React.FC<{
  data: Array<{ label: string; value: number; color?: string }>;
  height?: number;
  unit?: string;
  valueFormatter?: (v: number) => string;
}> = ({ data, height = 200, unit = "", valueFormatter }) => {
  if (data.length === 0) {
    return (
      <div style={{ height, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 12 }}>
        暂无测量分布数据
      </div>
    );
  }
  const vbW = 560;
  const vbH = Math.max(155, height);
  const padL = 48;
  const padR = 18;
  const padT = 22;
  const padB = 34;
  const pw = vbW - padL - padR;
  const ph = vbH - padT - padB;
  const maxVal = Math.max(1e-6, ...data.map((d) => d.value));
  const slot = pw / data.length;
  const bw = Math.min(42, Math.max(10, slot * 0.58));
  const fmt = valueFormatter ?? ((v: number) => (maxVal <= 1.05 ? `${(v * 100).toFixed(1)}%` : `${v.toFixed(0)}${unit}`));
  const maxChars = data.length <= 4 ? 18 : data.length <= 7 ? 12 : 9;

  return (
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
        return (
          <g key={f}>
            <line x1={padL} y1={y} x2={vbW - padR} y2={y} stroke="var(--chart-grid)" strokeWidth={1} />
            <text
              x={padL - 7}
              y={y + 3.5}
              textAnchor="end"
              fontSize={10}
              fontFamily="var(--font-mono)"
              fill="var(--chart-axis)"
            >
              {fmt(maxVal * f)}
            </text>
          </g>
        );
      })}

      {data.map((item, idx) => {
        const cx = padL + slot * (idx + 0.5);
        const bh = Math.max(2, (item.value / maxVal) * ph);
        const y = padT + ph - bh;
        const lbl = item.label.length > maxChars ? `${item.label.slice(0, maxChars - 1)}..` : item.label;
        return (
          <g key={`${item.label}-${idx}`}>
            <title>{`${item.label}: ${fmt(item.value)}`}</title>
            <rect
              x={cx - bw / 2}
              y={y}
              width={bw}
              height={bh}
              rx={3}
              fill={item.color ?? "var(--accent)"}
              fillOpacity={0.88}
            />
            {data.length <= 12 && (
              <text
                x={cx}
                y={y - 5}
                textAnchor="middle"
                fontSize={9.5}
                fontFamily="var(--font-mono)"
                fill="var(--text-secondary)"
              >
                {fmt(item.value)}
              </text>
            )}
            <text
              x={cx}
              y={vbH - 11}
              textAnchor="middle"
              fontSize={data.length > 9 ? 9 : 10.5}
              fontFamily="var(--font-mono)"
              fill="var(--text-secondary)"
            >
              {lbl}
            </text>
          </g>
        );
      })}
    </svg>
  );
};

export const GroupedBarComparisonSvg: React.FC<{
  bars: Array<{ bitstring: string; ideal: number; noisy: number; zne: number }>;
  height?: number;
}> = ({ bars, height = 205 }) => {
  if (bars.length === 0) {
    return (
      <div style={{ height, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 12 }}>
        暂无三路概率对比数据
      </div>
    );
  }
  const items = bars.slice(0, 8);
  const vbW = 580;
  const vbH = Math.max(175, height);
  const padL = 48;
  const padR = 16;
  const padT = 30;
  const padB = 34;
  const pw = vbW - padL - padR;
  const ph = vbH - padT - padB;
  const maxVal = Math.max(0.05, ...items.flatMap((b) => [b.ideal, b.noisy, b.zne]));
  const slot = pw / items.length;
  const bw = Math.min(16, Math.max(5, slot * 0.24));

  return (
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
      {/* Legend */}
      <g transform={`translate(${padL}, 16)`} fontSize={10.5} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
        <rect x={0} y={-8.5} width={9} height={9} rx={2} fill="var(--accent)" />
        <text x={13} y={0}>理想态矢</text>
        <rect x={82} y={-8.5} width={9} height={9} rx={2} fill="var(--rose)" />
        <text x={95} y={0}>含噪 Kraus</text>
        <rect x={182} y={-8.5} width={9} height={9} rx={2} fill="var(--emerald)" />
        <text x={195} y={0}>ZNE 缓解</text>
      </g>

      {[0, 0.25, 0.5, 0.75, 1].map((f) => {
        const y = padT + ph * (1 - f);
        return (
          <g key={f}>
            <line x1={padL} y1={y} x2={vbW - padR} y2={y} stroke="var(--chart-grid)" strokeWidth={1} />
            <text x={padL - 7} y={y + 3.5} textAnchor="end" fontSize={10} fontFamily="var(--font-mono)" fill="var(--chart-axis)">
              {(maxVal * f * 100).toFixed(0)}%
            </text>
          </g>
        );
      })}

      {items.map((item, idx) => {
        const cx = padL + slot * (idx + 0.5);
        const hIdeal = Math.max(1.5, (item.ideal / maxVal) * ph);
        const hNoisy = Math.max(1.5, (item.noisy / maxVal) * ph);
        const hZne = Math.max(1.5, (item.zne / maxVal) * ph);
        const ket = item.bitstring.startsWith("|") ? item.bitstring : `|${item.bitstring}>`;
        const shortKet = ket.length > 9 ? `${ket.slice(0, 8)}..` : ket;
        return (
          <g key={item.bitstring}>
            <title>{`${ket} | 理想=${(item.ideal * 100).toFixed(2)}% | 含噪=${(item.noisy * 100).toFixed(2)}% | ZNE=${(item.zne * 100).toFixed(2)}%`}</title>
            <rect x={cx - bw * 1.5 - 2} y={padT + ph - hIdeal} width={bw} height={hIdeal} rx={2} fill="var(--accent)" fillOpacity={0.92} />
            <rect x={cx - bw * 0.5} y={padT + ph - hNoisy} width={bw} height={hNoisy} rx={2} fill="var(--rose)" fillOpacity={0.86} />
            <rect x={cx + bw * 0.5 + 2} y={padT + ph - hZne} width={bw} height={hZne} rx={2} fill="var(--emerald)" fillOpacity={0.92} />
            <text x={cx} y={vbH - 11} textAnchor="middle" fontSize={items.length > 6 ? 9.5 : 10.5} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
              {shortKet}
            </text>
          </g>
        );
      })}
    </svg>
  );
};

export interface LineSeries {
  label: string;
  values: number[];
  color: string;
  dashed?: boolean;
}

export const MultiLinePlotSvg: React.FC<{
  xs: number[];
  series: LineSeries[];
  xLabel: string;
  yLabel?: string;
  logY?: boolean;
  refX?: { value: number; label: string };
  height?: number;
}> = ({ xs, series, xLabel, yLabel, logY = false, refX, height = 225 }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (xs.length === 0 || series.length === 0) {
    return (
      <div style={{ height, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 12 }}>
        暂无曲线数据
      </div>
    );
  }
  const vbW = 580;
  const vbH = Math.max(190, height);
  const padL = 68;
  const padR = 26;
  const padT = 32;
  const padB = 40;
  const pw = vbW - padL - padR;
  const ph = vbH - padT - padB;

  const transformY = (v: number) => (logY ? Math.log10(Math.max(1e-6, v)) : v);
  const allY = series.flatMap((s) => (Array.isArray(s.values) ? s.values : [])).filter((v) => Number.isFinite(v));
  if (allY.length === 0) {
    return (
      <div style={{ height, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 12 }}>
        暂无有限数值绘图点
      </div>
    );
  }
  const tyVals = allY.map(transformY);
  let loY = Math.min(...tyVals);
  let hiY = Math.max(...tyVals);
  if (Math.abs(hiY - loY) < 1e-6) {
    loY -= 0.5;
    hiY += 0.5;
  } else {
    const pad = (hiY - loY) * 0.08;
    loY -= pad;
    hiY += pad;
  }

  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const toX = (v: number) => padL + ((v - minX) / Math.max(1e-9, maxX - minX)) * pw;
  const toY = (v: number) => padT + (1 - (transformY(v) - loY) / Math.max(1e-9, hiY - loY)) * ph;

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => {
    const ty = loY + (hiY - loY) * f;
    const raw = logY ? Math.pow(10, ty) : ty;
    return {
      py: padT + ph * (1 - f),
      label: logY ? raw.toExponential(0) : Math.abs(raw) < 0.01 && raw !== 0 ? raw.toExponential(1) : raw.toFixed(2),
    };
  });

  const xTickIdx = [0, Math.floor((xs.length - 1) * 0.33), Math.floor((xs.length - 1) * 0.67), xs.length - 1];

  const handlePointerMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * vbW;
    if (relX < padL || relX > vbW - padR) {
      setHoverIdx(null);
      return;
    }
    const targetX = minX + ((relX - padL) / pw) * (maxX - minX);
    let best = 0;
    let bestDist = Infinity;
    for (let i = 0; i < xs.length; i++) {
      const d = Math.abs(xs[i] - targetX);
      if (d < bestDist) {
        bestDist = d;
        best = i;
      }
    }
    setHoverIdx(best);
  };

  return (
    <div style={{ position: "relative", width: "100%" }}>
      <svg
        viewBox={`0 0 ${vbW} ${vbH}`}
        onMouseMove={handlePointerMove}
        onMouseLeave={() => setHoverIdx(null)}
        style={{
          width: "100%",
          height,
          display: "block",
          borderRadius: "var(--radius-sm)",
          background: "var(--chart-surface)",
          border: "1px solid var(--border-hairline)",
          cursor: "crosshair",
        }}
      >
        {/* Grid & Y ticks */}
        {yTicks.map((t, i) => (
          <g key={i}>
            <line x1={padL} y1={t.py} x2={vbW - padR} y2={t.py} stroke="var(--chart-grid)" strokeWidth={1} />
            <text
              x={padL - 8}
              y={t.py + 3.5}
              textAnchor="end"
              fontSize={10.5}
              fontFamily="var(--font-mono)"
              fill="var(--chart-axis)"
            >
              {t.label}
            </text>
          </g>
        ))}

        {/* X ticks */}
        {Array.from(new Set(xTickIdx)).map((idx) => (
          <text
            key={idx}
            x={toX(xs[idx])}
            y={padT + ph + 16}
            textAnchor="middle"
            fontSize={10.5}
            fontFamily="var(--font-mono)"
            fill="var(--chart-axis)"
          >
            {xs[idx] < 0.1 && xs[idx] > 0 ? xs[idx].toFixed(3) : Number(xs[idx].toFixed(2))}
          </text>
        ))}

        {/* Reference Vertical Line */}
        {refX && refX.value >= minX && refX.value <= maxX && (
          <g>
            <line
              x1={toX(refX.value)}
              y1={padT}
              x2={toX(refX.value)}
              y2={padT + ph}
              stroke="var(--amber)"
              strokeWidth={1.3}
              strokeDasharray="4 3"
            />
            <text x={toX(refX.value) + 5} y={padT + 12} fontSize={10} fontFamily="var(--font-mono)" fill="var(--amber)">
              {refX.label}
            </text>
          </g>
        )}

        {/* Series Polylines & Markers */}
        {series.map((s) => {
          const pts = s.values
            .map((yv, i) => (i < xs.length && Number.isFinite(yv) ? `${toX(xs[i]).toFixed(1)},${toY(yv).toFixed(1)}` : null))
            .filter(Boolean)
            .join(" ");
          return (
            <g key={s.label}>
              <polyline
                fill="none"
                stroke={s.color}
                strokeWidth={2.1}
                strokeDasharray={s.dashed ? "5 4" : undefined}
                points={pts}
              />
              {s.values.length <= 24 &&
                s.values.map((yv, i) =>
                  i < xs.length && Number.isFinite(yv) ? (
                    <circle key={i} cx={toX(xs[i])} cy={toY(yv)} r={hoverIdx === i ? 4.4 : 2.8} fill={s.color} />
                  ) : null
                )}
            </g>
          );
        })}

        {/* Interactive Hover Crosshair */}
        {hoverIdx !== null && xs[hoverIdx] !== undefined && (
          <line
            x1={toX(xs[hoverIdx])}
            y1={padT}
            x2={toX(xs[hoverIdx])}
            y2={padT + ph}
            stroke="var(--text-muted)"
            strokeWidth={1}
            strokeDasharray="3 3"
          />
        )}

        {/* Legend */}
        <g transform={`translate(${padL}, 16)`}>
          {series.map((s, idx) => (
            <g key={s.label} transform={`translate(${idx * Math.min(160, Math.floor(pw / Math.max(1, series.length)))}, 0)`}>
              <line x1={0} y1={-3.5} x2={14} y2={-3.5} stroke={s.color} strokeWidth={2.2} strokeDasharray={s.dashed ? "4 2" : undefined} />
              <text x={18} y={0} fontSize={10.5} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
                {s.label.length > 20 ? `${s.label.slice(0, 19)}..` : s.label}
              </text>
            </g>
          ))}
        </g>

        {/* Axis titles */}
        <text x={padL + pw / 2} y={vbH - 6} textAnchor="middle" fontSize={11} fill="var(--text-secondary)">
          {xLabel}
        </text>
        {yLabel && (
          <text
            x={14}
            y={padT + ph / 2}
            textAnchor="middle"
            fontSize={10.5}
            fill="var(--text-secondary)"
            transform={`rotate(-90 14 ${padT + ph / 2})`}
          >
            {yLabel}
          </text>
        )}
      </svg>

      {/* Interactive Hover Numeric Readout Pill */}
      {hoverIdx !== null && xs[hoverIdx] !== undefined && (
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
          }}
        >
          <span>x={xs[hoverIdx] < 0.1 && xs[hoverIdx] > 0 ? xs[hoverIdx].toFixed(4) : xs[hoverIdx].toFixed(2)}</span>
          {series.map((s) => {
            const val = s.values[hoverIdx];
            if (!Number.isFinite(val)) return null;
            return (
              <span key={s.label} style={{ color: s.color }}>
                {s.label.split(" ")[0]}={Math.abs(val) < 0.01 && val !== 0 ? val.toExponential(2) : val.toFixed(4)}
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
};

export const WaterfallGanttSvg: React.FC<{ results: BatchPubResult[] }> = ({ results }) => {
  if (results.length === 0) return null;
  const rowH = 34;
  const padL = 148;
  const padR = 76;
  const padT = 30;
  const vbW = 560;
  const vbH = padT + results.length * rowH + 12;
  const pw = vbW - padL - padR;

  let cursor = 0;
  const spans = results.map((r) => {
    const start = cursor;
    const p = Math.max(0.01, r.trace_spans_ms.parse_ms);
    const c = Math.max(0.01, r.trace_spans_ms.compile_ms);
    const e = Math.max(0.01, r.trace_spans_ms.exec_ms);
    cursor += p + c + e;
    return { r, start, p, c, e, total: p + c + e };
  });
  const totalSpan = Math.max(0.1, cursor);

  return (
    <svg
      viewBox={`0 0 ${vbW} ${vbH}`}
      style={{
        width: "100%",
        height: Math.min(280, Math.max(138, vbH)),
        display: "block",
        borderRadius: "var(--radius-sm)",
        background: "var(--chart-surface)",
        border: "1px solid var(--border-hairline)",
      }}
    >
      {/* Crisp 11.5px Legend */}
      <g transform={`translate(${padL}, 18)`} fontSize={11} fontFamily="var(--font-mono)" fill="var(--text-secondary)">
        <rect x={0} y={-9} width={10} height={9} rx={2} fill="var(--amber)" />
        <text x={14} y={0}>解析</text>
        <rect x={58} y={-9} width={10} height={9} rx={2} fill="var(--accent)" />
        <text x={72} y={0}>SABRE 编译</text>
        <rect x={162} y={-9} width={10} height={9} rx={2} fill="var(--emerald)" />
        <text x={176} y={0}>C++20 执行</text>
      </g>

      {spans.map((sp, i) => {
        const y = padT + i * rowH;
        const x0 = padL + (sp.start / totalSpan) * pw;
        const wp = Math.max(4, (sp.p / totalSpan) * pw);
        const wc = Math.max(4, (sp.c / totalSpan) * pw);
        const we = Math.max(5, (sp.e / totalSpan) * pw);
        return (
          <g key={sp.r.pub_id}>
            <line x1={padL} y1={y + rowH / 2} x2={vbW - padR} y2={y + rowH / 2} stroke="var(--chart-grid)" />
            <text
              x={padL - 8}
              y={y + rowH / 2 + 4}
              textAnchor="end"
              fontSize={11.5}
              fontFamily="var(--font-mono)"
              fill="var(--text-primary)"
            >
              {sp.r.pub_id.length > 19 ? `${sp.r.pub_id.slice(0, 18)}..` : sp.r.pub_id}
            </text>
            <rect x={x0} y={y + 8} width={wp} height={17} rx={2} fill="var(--amber)" />
            <rect x={x0 + wp} y={y + 8} width={wc} height={17} rx={2} fill="var(--accent)" />
            <rect x={x0 + wp + wc} y={y + 8} width={we} height={17} rx={2} fill="var(--emerald)" />
            <text
              x={vbW - padR + 8}
              y={y + rowH / 2 + 4}
              fontSize={11.5}
              fontFamily="var(--font-mono)"
              fill="var(--text-secondary)"
            >
              {sp.total.toFixed(2)} ms
            </text>
          </g>
        );
      })}
    </svg>
  );
};

export const HeatmapCanvas: React.FC<{
  matrix: number[][];
  title?: string;
  xAxisLabel?: string;
  yAxisLabel?: string;
  showColorbar?: boolean;
  diverging?: boolean;
  height?: number;
}> = ({ matrix, title, xAxisLabel, yAxisLabel, showColorbar = true, diverging = true, height = 240 }) => {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || matrix.length === 0 || matrix[0].length === 0) return;
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth || 380;
    const h = height;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    const ctx = canvas.getContext("2d")!;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const rows = matrix.length;
    const cols = matrix[0].length;
    let minV = Infinity;
    let maxV = -Infinity;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const v = matrix[r][c];
        if (v < minV) minV = v;
        if (v > maxV) maxV = v;
      }
    }
    const maxAbs = Math.max(1e-6, Math.abs(minV), Math.abs(maxV));
    const padL = yAxisLabel ? 30 : 14;
    const padR = showColorbar ? 58 : 14;
    const padT = title ? 22 : 12;
    const padB = xAxisLabel ? 26 : 16;
    const plotW = Math.max(60, w - padL - padR);
    const plotH = Math.max(60, h - padT - padB);
    const cw = plotW / cols;
    const ch = plotH / rows;

    const colorForVal = (v: number): string => {
      if (diverging) {
        const t = Math.max(-1, Math.min(1, v / maxAbs));
        if (t >= 0) {
          const g = Math.round(110 + 130 * t);
          const b = Math.round(180 + 75 * t);
          return `rgb(${Math.round(30 + 30 * (1 - t))}, ${g}, ${b})`;
        }
        const k = -t;
        return `rgb(${Math.round(185 + 60 * k)}, ${Math.round(68 * (1 - k * 0.4))}, ${Math.round(78 * (1 - k * 0.3))})`;
      }
      const t = (v - minV) / Math.max(1e-6, maxV - minV);
      return `rgb(${Math.round(16 + 44 * t)}, ${Math.round(30 + 150 * t)}, ${Math.round(60 + 185 * t)})`;
    };

    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        ctx.fillStyle = colorForVal(matrix[r][c]);
        ctx.fillRect(padL + c * cw, padT + r * ch, Math.ceil(cw), Math.ceil(ch));
      }
    }

    // Plot border
    ctx.strokeStyle = "rgba(148,163,184,0.28)";
    ctx.lineWidth = 1;
    ctx.strokeRect(padL, padT, plotW, plotH);

    // Top title
    if (title) {
      ctx.fillStyle = "#94a3b8";
      ctx.font = "600 10.5px Consolas, monospace";
      ctx.textAlign = "left";
      ctx.fillText(title, padL, 14);
    }

    // X-axis label
    if (xAxisLabel) {
      ctx.fillStyle = "#94a3b8";
      ctx.font = "600 10.5px Consolas, monospace";
      ctx.textAlign = "center";
      ctx.fillText(xAxisLabel, padL + plotW / 2, h - 7);
    }

    // Y-axis rotated label
    if (yAxisLabel) {
      ctx.save();
      ctx.translate(12, padT + plotH / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.fillStyle = "#94a3b8";
      ctx.font = "600 10.5px Consolas, monospace";
      ctx.textAlign = "center";
      ctx.fillText(yAxisLabel, 0, 0);
      ctx.restore();
    }

    // Right-hand Colorbar scale
    if (showColorbar) {
      const cbX = padL + plotW + 10;
      const cbW = 10;
      const steps = 40;
      for (let i = 0; i < steps; i++) {
        const frac = 1 - i / (steps - 1);
        const val = minV + frac * (maxV - minV);
        ctx.fillStyle = colorForVal(val);
        ctx.fillRect(cbX, padT + (i / steps) * plotH, cbW, Math.ceil(plotH / steps) + 1);
      }
      ctx.strokeStyle = "rgba(148,163,184,0.35)";
      ctx.strokeRect(cbX, padT, cbW, plotH);
      ctx.fillStyle = "#94a3b8";
      ctx.font = "9.5px Consolas, monospace";
      ctx.textAlign = "left";
      ctx.fillText(maxV.toFixed(2), cbX + cbW + 4, padT + 8);
      if (diverging && minV < 0 && maxV > 0) {
        ctx.fillText("0.00", cbX + cbW + 4, padT + plotH / 2 + 3);
      }
      ctx.fillText(minV.toFixed(2), cbX + cbW + 4, padT + plotH);
    }
  }, [matrix, title, xAxisLabel, yAxisLabel, showColorbar, diverging, height]);

  return (
    <canvas
      ref={ref}
      style={{
        width: "100%",
        height,
        borderRadius: "var(--radius-sm)",
        border: "1px solid var(--border-hairline)",
        background: "var(--chart-surface)",
        display: "block",
      }}
    />
  );
};

export const BlochSphereCanvas: React.FC<{
  x: number;
  y: number;
  z: number;
  purity: number;
  label: string;
  theme: "dark" | "light";
  height?: number;
}> = ({ x, y, z, purity, label, theme, height = 210 }) => {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth || 260;
    const h = height;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    const ctx = canvas.getContext("2d")!;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const dark = theme === "dark";
    const cx = w * 0.5;
    const cy = h * 0.52;
    const rad = Math.min(w, h) * 0.34;
    const yaw = -0.62;
    const pitch = 0.34;
    const proj = (bx: number, by: number, bz: number) => {
      const x1 = bx * Math.sin(yaw) + by * Math.cos(yaw);
      const z1 = bx * Math.cos(yaw) - by * Math.sin(yaw);
      const y2 = bz * Math.cos(pitch) - z1 * Math.sin(pitch);
      return { sx: cx + x1 * rad, sy: cy - y2 * rad };
    };

    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, Math.PI * 2);
    ctx.fillStyle = dark ? "rgba(59,130,246,0.06)" : "rgba(37,99,235,0.05)";
    ctx.fill();
    ctx.strokeStyle = dark ? "rgba(148,163,184,0.3)" : "rgba(71,85,105,0.3)";
    ctx.lineWidth = 1.2;
    ctx.stroke();

    ctx.beginPath();
    for (let i = 0; i <= 48; i++) {
      const a = (i / 48) * Math.PI * 2;
      const p = proj(Math.cos(a), Math.sin(a), 0);
      if (i === 0) ctx.moveTo(p.sx, p.sy);
      else ctx.lineTo(p.sx, p.sy);
    }
    ctx.strokeStyle = dark ? "rgba(96,165,250,0.4)" : "rgba(37,99,235,0.35)";
    ctx.lineWidth = 1.1;
    ctx.stroke();

    const axes: Array<[[number, number, number], [number, number, number], string]> = [
      [[0, 0, -1], [0, 0, 1], "|0>"],
      [[-1, 0, 0], [1, 0, 0], "+X"],
      [[0, -1, 0], [0, 1, 0], "+Y"],
    ];
    ctx.font = "600 10px Consolas, monospace";
    axes.forEach(([a, b, tag]) => {
      const p1 = proj(...a);
      const p2 = proj(...b);
      ctx.beginPath();
      ctx.moveTo(p1.sx, p1.sy);
      ctx.lineTo(p2.sx, p2.sy);
      ctx.strokeStyle = dark ? "rgba(148,163,184,0.24)" : "rgba(71,85,105,0.22)";
      ctx.stroke();
      const pt = proj(b[0] * 1.18, b[1] * 1.18, b[2] * 1.15);
      ctx.fillStyle = dark ? "#94a3b8" : "#475569";
      ctx.textAlign = "center";
      ctx.fillText(tag, pt.sx, pt.sy + 3);
    });

    const orig = proj(0, 0, 0);
    const tip = proj(x, y, z);
    const len = Math.hypot(x, y, z);

    ctx.beginPath();
    ctx.moveTo(orig.sx, orig.sy);
    ctx.lineTo(tip.sx, tip.sy);
    ctx.strokeStyle = dark ? "#60a5fa" : "#2563eb";
    ctx.lineWidth = 2.6;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(tip.sx, tip.sy, len < 0.08 ? 5 : 4.5, 0, Math.PI * 2);
    ctx.fillStyle = len < 0.08 ? "#ef4444" : dark ? "#60a5fa" : "#2563eb";
    ctx.fill();

    ctx.fillStyle = dark ? "#f1f5f9" : "#0f172a";
    ctx.font = "600 11px Consolas, monospace";
    ctx.textAlign = "left";
    ctx.fillText(label, 10, 16);
    ctx.textAlign = "right";
    ctx.fillStyle = dark ? "#94a3b8" : "#475569";
    ctx.fillText(`P=${purity.toFixed(2)}`, w - 10, 16);
    ctx.textAlign = "center";
    ctx.font = "10px Consolas, monospace";
    ctx.fillText(`(${x.toFixed(2)}, ${y.toFixed(2)}, ${z.toFixed(2)})`, w / 2, h - 8);
  }, [x, y, z, purity, label, theme, height]);

  return (
    <canvas
      ref={ref}
      style={{
        width: "100%",
        height,
        borderRadius: "var(--radius-sm)",
        border: "1px solid var(--border-hairline)",
        background: "var(--chart-surface)",
        display: "block",
      }}
    />
  );
};
