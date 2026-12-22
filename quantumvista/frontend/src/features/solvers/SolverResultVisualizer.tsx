import React, { useState } from "react";
import { ChevronDown, ChevronRight, Download } from "lucide-react";
import { CopyButton, KpiCard, triggerDownload } from "../../components/ui/Primitives";
import { BarHistogramSvg, HeatmapCanvas, MultiLinePlotSvg } from "../../components/charts/ScientificSvgCharts";
import { formatScientificLabel } from "../../engine/scientificFormatters";

interface Props {
  mode: string;
  data: Record<string, any>;
}

function formatMetricVal(v: unknown): string {
  if (typeof v === "boolean") return v ? "通过" : "未通过";
  if (typeof v === "number") {
    if (!Number.isFinite(v)) return String(v);
    if (Math.abs(v) > 0 && Math.abs(v) < 1e-3) return v.toExponential(2);
    if (Math.abs(v) >= 10000) return v.toLocaleString(undefined, { maximumFractionDigits: 1 });
    return Number.isInteger(v) ? String(v) : v.toFixed(4);
  }
  return String(v);
}

export const SolverResultVisualizer: React.FC<Props> = ({ mode, data }) => {
  const [showRawJson, setShowRawJson] = useState(false);

  const kpis: Array<{ label: string; value: string; tone?: "default" | "emerald" | "blue" | "amber" | "rose" }> = [];
  const seenLabels = new Set<string>();
  const collectScalars = (obj: Record<string, any>) => {
    for (const [k, v] of Object.entries(obj)) {
      if (k === "mode" || k === "offline_note" || k === "note" || k.endsWith("_text") || k.endsWith("_hex")) continue;
      if (typeof v === "number" || typeof v === "boolean" || (typeof v === "string" && v.length <= 36)) {
        const label = formatScientificLabel(k);
        if (seenLabels.has(label)) continue;
        seenLabels.add(label);
        const tone =
          typeof v === "boolean"
            ? v
              ? "emerald"
              : "rose"
            : k.includes("fidelity") || k.includes("speedup") || k.includes("accuracy") || k.includes("suppression")
            ? "emerald"
            : k.includes("elapsed") || k.includes("ms")
            ? "blue"
            : "default";
        kpis.push({ label, value: formatMetricVal(v), tone });
      }
    }
  };
  collectScalars(data);
  for (const subKey of ["kpis", "summary", "metrics", "verification", "core_info", "benchmark"]) {
    if (data[subKey] && typeof data[subKey] === "object" && !Array.isArray(data[subKey])) {
      collectScalars(data[subKey]);
    }
  }
  const topKpis = kpis.slice(0, 8);

  let heatmap: { title: string; matrix: number[][]; xAxis?: string; yAxis?: string } | null = null;
  for (const [k, v] of Object.entries(data)) {
    if (Array.isArray(v) && v.length >= 4 && Array.isArray(v[0]) && v[0].length >= 4 && typeof v[0][0] === "number") {
      const isWigner = k.includes("wigner");
      heatmap = {
        title: formatScientificLabel(k),
        matrix: v as number[][],
        xAxis: isWigner ? "位置正交分量 q" : "索引 / 模式 j",
        yAxis: isWigner ? "动量正交分量 p" : "时间步 / 模式 i",
      };
      break;
    }
    if (v && typeof v === "object" && !Array.isArray(v)) {
      for (const [sk, sv] of Object.entries(v)) {
        if (Array.isArray(sv) && sv.length >= 4 && Array.isArray(sv[0]) && sv[0].length >= 4 && typeof sv[0][0] === "number") {
          heatmap = {
            title: `${formatScientificLabel(k)} · ${formatScientificLabel(sk)}`,
            matrix: sv as number[][],
            xAxis: "泡利基 / 索引 j",
            yAxis: "泡利基 / 索引 i",
          };
          break;
        }
      }
    }
    if (heatmap) break;
  }

  const curveCharts: Array<{
    title: string;
    xs: number[];
    xLabel: string;
    yLabel?: string;
    series: Array<{ label: string; values: number[]; color: string; dashed?: boolean }>;
  }> = [];
  const palette = ["var(--accent-bright)", "var(--emerald)", "var(--amber)", "var(--rose)"];

  const extractCurveFromObjList = (rawKey: string, arr: Array<Record<string, any>>) => {
    if (arr.length < 3 || typeof arr[0] !== "object" || arr[0] === null) return;
    const numKeys = Object.keys(arr[0]).filter((k) => typeof arr[0][k] === "number");
    if (numKeys.length < 2) return;
    const xKey =
      numKeys.find((k) => /^(r_|bond|distance|step|iter|epoch|cycle|time|t_|p_|h_|beta|qubits|depth|degree|n_|snr|layer)/i.test(k)) ??
      numKeys[0];
    const yKeys = numKeys.filter((k) => k !== xKey && !/seed|index|trials|_err_mha$/i.test(k)).slice(0, 3);
    if (yKeys.length === 0) return;
    const inferredYLabel = yKeys.every((k) => k.endsWith("_ha"))
      ? "能量 (Ha)"
      : yKeys.some((k) => k.includes("ler"))
      ? "逻辑错误率 LER"
      : formatScientificLabel(yKeys[0]);
    curveCharts.push({
      title: formatScientificLabel(rawKey),
      xs: arr.map((row) => Number(row[xKey])),
      xLabel: formatScientificLabel(xKey),
      yLabel: inferredYLabel,
      series: yKeys.map((yk, idx) => ({
        label: formatScientificLabel(yk),
        values: arr.map((row) => Number(row[yk])),
        color: palette[idx % palette.length],
        dashed: idx === 2,
      })),
    });
  };

  for (const [k, v] of Object.entries(data)) {
    if (Array.isArray(v) && v.length >= 3 && typeof v[0] === "object" && !Array.isArray(v[0])) {
      extractCurveFromObjList(k, v);
    } else if (Array.isArray(v) && v.length >= 4 && typeof v[0] === "number" && curveCharts.length < 2) {
      curveCharts.push({
        title: formatScientificLabel(k),
        xs: v.map((_, i) => i),
        xLabel: "迭代步 / 索引",
        yLabel: formatScientificLabel(k),
        series: [{ label: formatScientificLabel(k), values: v as number[], color: palette[0] }],
      });
    } else if (v && typeof v === "object" && !Array.isArray(v)) {
      for (const [sk, sv] of Object.entries(v)) {
        if (Array.isArray(sv) && sv.length >= 3 && typeof sv[0] === "object" && !Array.isArray(sv[0]) && curveCharts.length < 2) {
          extractCurveFromObjList(sk, sv);
        }
      }
    }
    if (curveCharts.length >= 2) break;
  }

  let barData: { title: string; items: Array<{ label: string; value: number }> } | null = null;
  for (const [k, v] of Object.entries(data)) {
    if (v && typeof v === "object" && !Array.isArray(v) && /prob|count|hist|dist|states|spectrum|energies/i.test(k)) {
      const entries = Object.entries(v)
        .filter(([, val]) => typeof val === "number")
        .map(([lbl, val]) => ({ label: lbl, value: Number(val) }))
        .slice(0, 12);
      if (entries.length >= 2) {
        barData = { title: formatScientificLabel(k), items: entries };
        break;
      }
    }
  }

  let tableData: { title: string; columns: string[]; rows: Array<Record<string, any>> } | null = null;
  for (const [k, v] of Object.entries(data)) {
    if (Array.isArray(v) && v.length > 0 && typeof v[0] === "object" && !Array.isArray(v[0])) {
      const cols = Object.keys(v[0])
        .filter((col) => typeof v[0][col] !== "object" || v[0][col] === null)
        .slice(0, 7);
      if (cols.length >= 2) {
        tableData = { title: formatScientificLabel(k), columns: cols, rows: v.slice(0, 14) };
        break;
      }
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {topKpis.length > 0 && (
        <div className="qv-kpi-grid-4">
          {topKpis.map((item, idx) => (
            <KpiCard key={`${item.label}-${idx}`} label={item.label} value={item.value} tone={item.tone} inset />
          ))}
        </div>
      )}

      <div className={heatmap && curveCharts.length > 0 ? "qv-grid-2" : undefined} style={{ display: "grid", gap: 14 }}>
        {heatmap && (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <div className="qv-card-title">{heatmap.title}</div>
            <HeatmapCanvas
              matrix={heatmap.matrix}
              title={heatmap.title}
              xAxisLabel={heatmap.xAxis}
              yAxisLabel={heatmap.yAxis}
              showColorbar
              diverging
              height={245}
            />
          </div>
        )}

        {curveCharts.map((chart, idx) => (
          <div key={idx} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <div className="qv-card-title">{chart.title}</div>
            <MultiLinePlotSvg
              xs={chart.xs}
              series={chart.series}
              xLabel={chart.xLabel}
              yLabel={chart.yLabel}
              height={235}
            />
          </div>
        ))}
      </div>

      {barData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div className="qv-card-title">{barData.title}</div>
          <BarHistogramSvg data={barData.items} height={195} />
        </div>
      )}

      {tableData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div className="qv-card-title">{tableData.title}</div>
          <div className="qv-table-wrap">
            <table className="qv-table">
              <thead>
                <tr>
                  {tableData.columns.map((c) => (
                    <th key={c}>{formatScientificLabel(c)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {tableData.rows.map((row, rIdx) => (
                  <tr key={rIdx}>
                    {tableData.columns.map((c) => (
                      <td key={c} className={typeof row[c] === "number" ? "qv-mono" : undefined}>
                        {formatMetricVal(row[c])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div style={{ borderTop: "1px solid var(--border-hairline)", paddingTop: 10 }}>
        <div className="qv-row" style={{ justifyContent: "space-between" }}>
          <button type="button" className="qv-btn sm ghost" onClick={() => setShowRawJson((v) => !v)}>
            {showRawJson ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
            <span>结构化 JSON 载荷</span>
          </button>
          <div className="qv-row" style={{ gap: 6 }}>
            <CopyButton text={JSON.stringify(data, null, 2)} label="复制 JSON" />
            <button
              type="button"
              className="qv-btn sm"
              onClick={() => triggerDownload(`qv_${mode}_result.json`, JSON.stringify(data, null, 2), "application/json")}
            >
              <Download size={12} />
              <span>导出 JSON</span>
            </button>
          </div>
        </div>
        {showRawJson && (
          <pre className="qv-code-block" style={{ marginTop: 8, maxHeight: 260, overflowY: "auto" }}>
            {JSON.stringify(data, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
};
