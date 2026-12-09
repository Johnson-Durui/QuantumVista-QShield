import React from "react";
import { AlertTriangle } from "lucide-react";
import { MoscaTimelineSvg } from "../components/VisualCharts";
import type {
  ComplianceAssessResponse,
  OverviewSummary,
} from "../types/qshield";

interface OverviewMoscaPanelProps {
  xYears: number;
  yYears: number;
  zYears: number;
  assessBusy: boolean;
  compliance: ComplianceAssessResponse | null;
  overview: OverviewSummary | null;
  onChangeX: (v: number) => void;
  onChangeY: (v: number) => void;
  onChangeZ: (v: number) => void;
}

export const OverviewMoscaPanel: React.FC<OverviewMoscaPanelProps> = ({
  xYears,
  yYears,
  zYears,
  assessBusy,
  compliance,
  overview,
  onChangeX,
  onChangeY,
  onChangeZ,
}) => {
  const mosca = compliance?.mosca;
  const frameworks = compliance?.frameworks || [];
  const atRisk = mosca ? mosca.hndl_at_risk : xYears + yYears > zYears;

  const progressItems =
    frameworks.length > 0
      ? frameworks.map((f) => ({
          name: f.name,
          score: f.score,
          meta: `${f.controls_passed}/${f.controls_total} 控制项 | 目标 ${f.target_year}`,
        }))
      : (overview?.compliance_progress || []).map((c) => ({
          name: c.standard,
          score: c.score,
          meta: `合规节点 ${c.deadline}`,
        }));

  return (
    <section className="qs-card">
      <div className="qs-card-head">
        <span className="qs-card-title">
          <AlertTriangle
            size={15}
            style={{
              color: atRisk ? "var(--risk-critical)" : "var(--risk-safe)",
            }}
          />
          Mosca 不等式 (X + Y &gt; Z) 迁移时间轴与合规进度
        </span>
        <span className={`qs-pill ${atRisk ? "critical" : "safe"}`}>
          {assessBusy
            ? "重算中..."
            : atRisk
              ? `HNDL 暴露窗口 +${(xYears + yYears - zYears).toFixed(0)} 年`
              : `安全余量 ${(zYears - xYears - yYears).toFixed(0)} 年`}
        </span>
      </div>

      <MoscaTimelineSvg xYears={xYears} yYears={yYears} zYears={zYears} />

      <div className="qs-kpi-grid-3">
        <label className="qs-field">
          <span className="qs-between" style={{ fontSize: 11 }}>
            <span style={{ color: "var(--text-secondary)" }}>数据保密年限 X</span>
            <span className="qs-mono">{xYears} 年</span>
          </span>
          <input
            type="range"
            className="qs-range"
            min={1}
            max={20}
            value={xYears}
            onChange={(e) => onChangeX(Number(e.target.value))}
          />
        </label>

        <label className="qs-field">
          <span className="qs-between" style={{ fontSize: 11 }}>
            <span style={{ color: "var(--text-secondary)" }}>系统迁移周期 Y</span>
            <span className="qs-mono">{yYears} 年</span>
          </span>
          <input
            type="range"
            className="qs-range"
            min={1}
            max={10}
            value={yYears}
            onChange={(e) => onChangeY(Number(e.target.value))}
          />
        </label>

        <label className="qs-field">
          <span className="qs-between" style={{ fontSize: 11 }}>
            <span style={{ color: "var(--text-secondary)" }}>CRQC 破译预期 Z</span>
            <span className="qs-mono">{zYears} 年</span>
          </span>
          <input
            type="range"
            className="qs-range"
            min={5}
            max={20}
            value={zYears}
            onChange={(e) => onChangeZ(Number(e.target.value))}
          />
        </label>
      </div>

      {mosca?.summary_zh && (
        <div className={`qs-banner ${atRisk ? "critical" : "safe"}`}>
          <span style={{ lineHeight: 1.5 }}>{mosca.summary_zh}</span>
        </div>
      )}

      <div className="qs-col" style={{ gap: 8 }}>
        {progressItems.map((item) => (
          <div key={item.name} className="qs-col" style={{ gap: 4 }}>
            <div className="qs-between" style={{ fontSize: 11.5 }}>
              <span style={{ fontWeight: 550 }}>{item.name}</span>
              <span className="qs-mono" style={{ color: "var(--text-secondary)" }}>
                {Math.round(item.score)}% | {item.meta}
              </span>
            </div>
            <div className="qs-progress-track">
              <div
                className="qs-progress-fill"
                style={{
                  width: `${Math.min(100, Math.max(0, item.score))}%`,
                  background:
                    item.score >= 75
                      ? "var(--risk-safe)"
                      : item.score >= 50
                        ? "var(--risk-medium)"
                        : "var(--risk-high)",
                }}
              />
            </div>
          </div>
        ))}
      </div>
    </section>
  );
};
