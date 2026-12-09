import React from "react";
import type { RiskSeverity } from "../types/qshield";

export function riskColor(risk: RiskSeverity): string {
  const r = (risk || "").toUpperCase();
  if (r === "CRITICAL") return "var(--risk-critical)";
  if (r === "HIGH") return "var(--risk-high)";
  if (r === "MEDIUM") return "var(--risk-medium)";
  return "var(--risk-safe)";
}

export function riskPillClass(risk: RiskSeverity): string {
  const r = (risk || "").toUpperCase();
  if (r === "CRITICAL") return "critical";
  if (r === "HIGH") return "high";
  if (r === "MEDIUM") return "medium";
  return "safe";
}

export function riskLabelZh(risk: RiskSeverity): string {
  const r = (risk || "").toUpperCase();
  if (r === "CRITICAL") return "高危";
  if (r === "HIGH") return "较高";
  if (r === "MEDIUM") return "待迁移";
  if (r === "SAFE" || r === "LOW") return "已抗量子";
  return risk;
}

interface RiskDistItem {
  category: string;
  risk: RiskSeverity;
  count: number;
  algorithms: string[];
}

export const AlgorithmRiskDonutChart: React.FC<{
  items: RiskDistItem[];
  score: number;
  grade: string;
}> = ({ items, score, grade }) => {
  const total = items.reduce((sum, it) => sum + Math.max(0, it.count), 0);
  const radius = 58;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;

  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "160px minmax(0, 1fr)",
        gap: 16,
        alignItems: "center",
      }}
    >
      <svg
        width="156"
        height="156"
        viewBox="0 0 156 156"
        role="img"
        aria-label="算法风险分布环形图"
      >
        <circle
          cx="78"
          cy="78"
          r={radius}
          fill="none"
          stroke="var(--chart-grid)"
          strokeWidth="15"
        />
        {total > 0 &&
          items.map((item, idx) => {
            const frac = item.count / total;
            const dash = frac * circumference;
            const seg = (
              <circle
                key={`${item.category}-${idx}`}
                cx="78"
                cy="78"
                r={radius}
                fill="none"
                stroke={riskColor(item.risk)}
                strokeWidth="15"
                strokeDasharray={`${Math.max(0, dash - 2)} ${circumference}`}
                strokeDashoffset={-offset}
                transform="rotate(-90 78 78)"
              />
            );
            offset += dash;
            return seg;
          })}
        <text
          x="78"
          y="73"
          textAnchor="middle"
          fill="var(--text-primary)"
          fontSize="24"
          fontWeight="700"
          fontFamily="var(--font-mono)"
        >
          {Math.round(score)}
        </text>
        <text
          x="78"
          y="93"
          textAnchor="middle"
          fill="var(--text-muted)"
          fontSize="11"
          fontFamily="var(--font-sans)"
        >
          就绪度 ({grade})
        </text>
      </svg>

      <div className="qs-col" style={{ gap: 9 }}>
        {items.map((item, idx) => {
          const pct = total > 0 ? Math.round((item.count / total) * 100) : 0;
          return (
            <div key={`${item.category}-${idx}`} className="qs-col" style={{ gap: 4 }}>
              <div className="qs-between" style={{ fontSize: 12 }}>
                <span className="qs-row" style={{ gap: 7 }}>
                  <span
                    style={{
                      width: 8,
                      height: 8,
                      borderRadius: 2,
                      background: riskColor(item.risk),
                      flexShrink: 0,
                    }}
                  />
                  <span style={{ fontWeight: 550 }}>{item.category}</span>
                </span>
                <span className="qs-mono" style={{ color: "var(--text-secondary)" }}>
                  {item.count} 项 ({pct}%)
                </span>
              </div>
              <div className="qs-progress-track">
                <div
                  className="qs-progress-fill"
                  style={{
                    width: `${pct}%`,
                    background: riskColor(item.risk),
                  }}
                />
              </div>
              {item.algorithms.length > 0 && (
                <div
                  className="qs-mono"
                  style={{ fontSize: 10.5, color: "var(--text-muted)" }}
                >
                  {item.algorithms.slice(0, 5).join(" / ")}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export const MoscaTimelineSvg: React.FC<{
  xYears: number;
  yYears: number;
  zYears: number;
}> = ({ xYears, yYears, zYears }) => {
  const maxAxis = Math.max(20, xYears + yYears + 2, zYears + 2);
  const w = 460;
  const padL = 14;
  const padR = 16;
  const usableW = w - padL - padR;
  const scale = (v: number) => padL + (Math.min(v, maxAxis) / maxAxis) * usableW;
  const xEnd = scale(xYears);
  const xyEnd = scale(xYears + yYears);
  const zPos = scale(zYears);
  const atRisk = xYears + yYears > zYears;

  return (
    <svg
      viewBox={`0 0 ${w} 102`}
      width="100%"
      style={{
        display: "block",
        background: "var(--chart-surface)",
        borderRadius: 6,
        border: "1px solid var(--border-hairline)",
      }}
      role="img"
      aria-label="Mosca 不等式时间轴"
    >
      {[0, 5, 10, 15, 20].map((yr) => {
        if (yr > maxAxis) return null;
        const gx = scale(yr);
        return (
          <g key={yr}>
            <line
              x1={gx}
              y1={14}
              x2={gx}
              y2={76}
              stroke="var(--chart-grid)"
              strokeDasharray="2 3"
            />
            <text
              x={gx}
              y={92}
              textAnchor="middle"
              fill="var(--chart-axis)"
              fontSize="10"
              fontFamily="var(--font-mono)"
            >
              +{yr}年
            </text>
          </g>
        );
      })}

      <line
        x1={zPos}
        y1={20}
        x2={zPos}
        y2={27}
        stroke={atRisk ? "var(--risk-critical)" : "var(--risk-safe)"}
        strokeWidth="2"
      />
      <line
        x1={zPos}
        y1={27}
        x2={zPos}
        y2={47}
        stroke={atRisk ? "var(--risk-critical)" : "var(--risk-safe)"}
        strokeWidth="1.5"
        strokeDasharray="2 2"
        opacity={0.35}
      />
      <line
        x1={zPos}
        y1={47}
        x2={zPos}
        y2={78}
        stroke={atRisk ? "var(--risk-critical)" : "var(--risk-safe)"}
        strokeWidth="2"
      />

      <rect
        x={padL}
        y={28}
        width={Math.max(4, xEnd - padL)}
        height={18}
        rx={3}
        fill="var(--risk-medium)"
        opacity={0.88}
      />
      <text
        x={padL + Math.max(4, xEnd - padL) / 2}
        y={40}
        textAnchor="middle"
        fill="#04121d"
        fontSize="10"
        fontWeight="700"
        fontFamily="var(--font-mono)"
      >
        X={xYears}年
      </text>

      <rect
        x={xEnd}
        y={28}
        width={Math.max(4, xyEnd - xEnd)}
        height={18}
        rx={3}
        fill="var(--risk-high)"
        opacity={0.92}
      />
      <text
        x={xEnd + Math.max(4, xyEnd - xEnd) / 2}
        y={40}
        textAnchor="middle"
        fill="#1c1100"
        fontSize="10"
        fontWeight="700"
        fontFamily="var(--font-mono)"
      >
        Y={yYears}年
      </text>

      {atRisk && (
        <rect
          x={zPos}
          y={52}
          width={Math.max(4, xyEnd - zPos)}
          height={12}
          rx={2}
          fill="var(--risk-critical)"
          opacity={0.85}
        />
      )}

      <rect
        x={Math.min(w - 108, Math.max(padL, zPos - 48))}
        y={4}
        width="96"
        height="16"
        rx="3"
        fill={atRisk ? "var(--risk-critical)" : "var(--risk-safe)"}
      />
      <text
        x={Math.min(w - 60, Math.max(padL + 48, zPos))}
        y={15}
        textAnchor="middle"
        fill="#ffffff"
        fontSize="9.5"
        fontWeight="700"
        fontFamily="var(--font-mono)"
      >
        CRQC 阈值 Z={zYears}年
      </text>
    </svg>
  );
};

export { BenchmarkBarsSvg, TlsHandshakeBarChart } from "./PerformanceCharts";
