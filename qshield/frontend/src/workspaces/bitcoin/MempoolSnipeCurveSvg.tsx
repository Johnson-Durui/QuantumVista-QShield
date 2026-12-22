import React, { useMemo, useState } from "react";
import type { BtcMempoolRacePoint } from "../../types/bitcoin";
import { BLOCK_INTERVAL_SEC, fmtPct, fmtSec, poissonSnipeProb } from "./btcFormat";

interface MempoolSnipeCurveSvgProps {
  /** Backend curve (preferred). Falls back to the closed-form Poisson model when empty. */
  curve: BtcMempoolRacePoint[];
  shorSec: number;
  congestionMultiplier: number;
  congested: boolean;
}

const W = 720;
const H = 260;
const PAD_L = 46;
const PAD_R = 18;
const PAD_T = 18;
const PAD_B = 38;
const X_MIN = 30;
const X_MAX = 86400;

const lx = (sec: number) => {
  const c = Math.min(X_MAX, Math.max(X_MIN, sec));
  return (
    PAD_L +
    ((Math.log10(c) - Math.log10(X_MIN)) / (Math.log10(X_MAX) - Math.log10(X_MIN))) *
      (W - PAD_L - PAD_R)
  );
};
const ly = (p: number) => PAD_T + (1 - Math.min(1, Math.max(0, p))) * (H - PAD_T - PAD_B);
const invX = (px: number) => {
  const f = (px - PAD_L) / (W - PAD_L - PAD_R);
  return 10 ** (Math.log10(X_MIN) + f * (Math.log10(X_MAX) - Math.log10(X_MIN)));
};

/** Log-x linear interpolation over a sorted curve. */
function interp(
  pts: Array<{ x: number; y: number }>,
  x: number
): number {
  if (pts.length === 0) return 0;
  if (x <= pts[0].x) return pts[0].y;
  if (x >= pts[pts.length - 1].x) return pts[pts.length - 1].y;
  for (let i = 1; i < pts.length; i++) {
    if (x <= pts[i].x) {
      const a = pts[i - 1];
      const b = pts[i];
      const t = (Math.log(x) - Math.log(a.x)) / (Math.log(b.x) - Math.log(a.x) || 1);
      return a.y + t * (b.y - a.y);
    }
  }
  return pts[pts.length - 1].y;
}

function toPath(pts: Array<{ x: number; y: number }>): string {
  return pts
    .map((p, i) => `${i === 0 ? "M" : "L"}${lx(p.x).toFixed(1)},${ly(p.y).toFixed(1)}`)
    .join(" ");
}

export const MempoolSnipeCurveSvg: React.FC<MempoolSnipeCurveSvgProps> = ({
  curve,
  shorSec,
  congestionMultiplier,
  congested,
}) => {
  const [hoverSec, setHoverSec] = useState<number | null>(null);
  const fromBackend = curve.length >= 2;

  const { normal, jam } = useMemo(() => {
    if (fromBackend) {
      const sorted = [...curve]
        .filter((c) => c.shor_runtime_sec > 0)
        .sort((a, b) => a.shor_runtime_sec - b.shor_runtime_sec);
      return {
        normal: sorted.map((c) => ({ x: c.shor_runtime_sec, y: c.normal_mempool_snipe_prob })),
        jam: sorted.map((c) => ({ x: c.shor_runtime_sec, y: c.congested_mempool_snipe_prob })),
      };
    }
    const xs: number[] = [];
    for (let i = 0; i <= 80; i++) {
      xs.push(10 ** (Math.log10(X_MIN) + (i / 80) * (Math.log10(X_MAX) - Math.log10(X_MIN))));
    }
    const jamMult = Math.max(congestionMultiplier, 6);
    return {
      normal: xs.map((x) => ({ x, y: poissonSnipeProb(x, 1) })),
      jam: xs.map((x) => ({ x, y: poissonSnipeProb(x, jamMult) })),
    };
  }, [curve, fromBackend, congestionMultiplier]);

  const markerSec = hoverSec ?? shorSec;
  const pNormal = interp(normal, markerSec);
  const pJam = interp(jam, markerSec);
  const activeP = congested ? pJam : pNormal;

  const xTicks = [30, 60, 300, 600, 1800, 3600, 21600, 86400];
  const yTicks = [0, 0.25, 0.5, 0.75, 1];

  return (
    <div className="qs-col" style={{ gap: 6 }}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="qs-btc-chart-surface"
        role="img"
        aria-label="内存池抢跑成功概率泊松曲线"
        onMouseLeave={() => setHoverSec(null)}
        onMouseMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const px = ((e.clientX - rect.left) / rect.width) * W;
          if (px < PAD_L || px > W - PAD_R) {
            setHoverSec(null);
            return;
          }
          setHoverSec(invX(px));
        }}
      >
        <defs>
          <linearGradient id="btcSnipeFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--risk-critical)" stopOpacity="0.28" />
            <stop offset="100%" stopColor="var(--risk-critical)" stopOpacity="0" />
          </linearGradient>
        </defs>

        {/* Danger zone: Shor faster than one block interval */}
        <rect
          x={lx(X_MIN)}
          y={PAD_T}
          width={lx(BLOCK_INTERVAL_SEC) - lx(X_MIN)}
          height={H - PAD_T - PAD_B}
          fill="var(--risk-critical-soft)"
          opacity={0.55}
        />

        {yTicks.map((t) => (
          <g key={`y${t}`}>
            <line x1={PAD_L} x2={W - PAD_R} y1={ly(t)} y2={ly(t)} stroke="var(--chart-grid)" />
            <text
              x={PAD_L - 6}
              y={ly(t) + 3.5}
              textAnchor="end"
              fill="var(--chart-axis)"
              fontSize="10"
              fontFamily="var(--font-mono)"
            >
              {Math.round(t * 100)}%
            </text>
          </g>
        ))}
        {xTicks.map((t) => (
          <g key={`x${t}`}>
            <line
              x1={lx(t)}
              x2={lx(t)}
              y1={PAD_T}
              y2={H - PAD_B}
              stroke="var(--chart-grid)"
              strokeDasharray="2 3"
            />
            <text
              x={lx(t)}
              y={H - PAD_B + 14}
              textAnchor="middle"
              fill="var(--chart-axis)"
              fontSize="10"
              fontFamily="var(--font-mono)"
            >
              {fmtSec(t)}
            </text>
          </g>
        ))}
        <text
          x={(PAD_L + W - PAD_R) / 2}
          y={H - 6}
          textAnchor="middle"
          fill="var(--text-muted)"
          fontSize="10.5"
        >
          CRQC Shor ECDLP 私钥恢复耗时 (对数轴)
        </text>

        {/* 600s threshold */}
        <line
          x1={lx(BLOCK_INTERVAL_SEC)}
          x2={lx(BLOCK_INTERVAL_SEC)}
          y1={PAD_T - 4}
          y2={H - PAD_B}
          stroke="var(--risk-high)"
          strokeWidth="1.6"
          strokeDasharray="5 3"
        />
        <text
          x={lx(BLOCK_INTERVAL_SEC) + 5}
          y={PAD_T + 9}
          fill="var(--risk-high)"
          fontSize="10"
          fontWeight="700"
          fontFamily="var(--font-mono)"
        >
          600s 平均出块阈值
        </text>

        {/* Curves */}
        <path
          d={`${toPath(normal)} L${lx(normal[normal.length - 1]?.x ?? X_MAX)},${ly(0)} L${lx(normal[0]?.x ?? X_MIN)},${ly(0)} Z`}
          fill="url(#btcSnipeFill)"
          opacity={congested ? 0.35 : 1}
        />
        <path
          d={toPath(normal)}
          fill="none"
          stroke="var(--risk-critical)"
          strokeWidth={congested ? 1.4 : 2.4}
          opacity={congested ? 0.55 : 1}
        />
        <path
          d={toPath(jam)}
          fill="none"
          stroke="var(--risk-high)"
          strokeWidth={congested ? 2.4 : 1.4}
          strokeDasharray={congested ? undefined : "6 4"}
          opacity={congested ? 1 : 0.7}
        />

        {/* Marker */}
        <line
          x1={lx(markerSec)}
          x2={lx(markerSec)}
          y1={PAD_T}
          y2={H - PAD_B}
          stroke="var(--text-secondary)"
          strokeWidth="1"
          opacity={0.75}
        />
        <circle cx={lx(markerSec)} cy={ly(pNormal)} r={4.2} fill="var(--risk-critical)" stroke="var(--chart-surface)" strokeWidth="1.5" />
        <circle cx={lx(markerSec)} cy={ly(pJam)} r={4.2} fill="var(--risk-high)" stroke="var(--chart-surface)" strokeWidth="1.5" />
        <g transform={`translate(${Math.min(W - PAD_R - 176, Math.max(PAD_L + 4, lx(markerSec) + 8))}, ${PAD_T + 18})`}>
          <rect width="170" height="50" rx="5" fill="var(--bg-surface)" stroke="var(--border-strong)" />
          <text x="8" y="15" fill="var(--text-primary)" fontSize="10.5" fontWeight="700" fontFamily="var(--font-mono)">
            t_Shor = {fmtSec(markerSec)}
          </text>
          <text x="8" y="30" fill="var(--risk-critical)" fontSize="10" fontFamily="var(--font-mono)">
            正常出块抢跑 {fmtPct(pNormal)}
          </text>
          <text x="8" y="43" fill="var(--risk-high)" fontSize="10" fontFamily="var(--font-mono)">
            拥堵内存池抢跑 {fmtPct(pJam)}
          </text>
        </g>
      </svg>

      <div className="qs-between" style={{ fontSize: 11 }}>
        <span className="qs-row" style={{ gap: 12 }}>
          <span className="qs-row" style={{ gap: 5 }}>
            <span style={{ width: 14, height: 3, background: "var(--risk-critical)", borderRadius: 2 }} />
            normal · τ = 600 s
          </span>
          <span className="qs-row" style={{ gap: 5 }}>
            <span style={{ width: 14, height: 3, background: "var(--risk-high)", borderRadius: 2 }} />
            congested · 延迟确认窗口
          </span>
          <span className="qs-mono" style={{ color: "var(--text-muted)" }}>
            P(snipe) = P(T_conf &gt; t_Shor) = e^(−t/τ)
          </span>
        </span>
        <span className="qs-mono" style={{ color: activeP > 0.5 ? "var(--risk-critical)" : "var(--text-secondary)" }}>
          {fromBackend ? "C++20/后端泊松仿真曲线" : "解析泊松模型"} · 当前 {congested ? "拥堵" : "正常"} {fmtPct(activeP)}
        </span>
      </div>
    </div>
  );
};
