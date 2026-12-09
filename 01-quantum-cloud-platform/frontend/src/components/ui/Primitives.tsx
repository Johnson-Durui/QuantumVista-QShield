import React, { useState } from "react";
import { Check, Copy, Download, Play, X } from "lucide-react";
import { CloudJobRecord } from "../../types/cloud";
import { exportCloudJob, replayCloudJob } from "../../engine/apiClient";
import { BarHistogramSvg } from "../charts/ScientificSvgCharts";

export const KpiCard: React.FC<{
  label: string;
  value: string | number;
  sub?: string;
  tone?: "default" | "emerald" | "blue" | "amber" | "rose";
  inset?: boolean;
}> = ({ label, value, sub, tone = "default", inset = false }) => {
  const valueColor =
    tone === "emerald"
      ? "var(--emerald)"
      : tone === "blue"
      ? "var(--accent-bright)"
      : tone === "amber"
      ? "var(--amber)"
      : tone === "rose"
      ? "var(--rose)"
      : "var(--text-primary)";

  return (
    <div className={`qv-kpi ${inset ? "inset" : ""}`}>
      <div className="qv-kpi-label">{label}</div>
      <div className="qv-kpi-value" style={{ color: valueColor }}>
        {value}
      </div>
      {sub && <div className="qv-kpi-sub">{sub}</div>}
    </div>
  );
};

export const StatusPill: React.FC<{
  label: string;
  tone?: "default" | "emerald" | "blue" | "amber" | "rose";
  dot?: boolean;
}> = ({ label, tone = "default", dot = false }) => {
  const cls = tone === "default" ? "qv-pill" : `qv-pill ${tone}`;
  return (
    <span className={cls}>
      {dot && (
        <span
          style={{
            width: 6,
            height: 6,
            borderRadius: "50%",
            background: "currentColor",
          }}
        />
      )}
      {label}
    </span>
  );
};

export function formatJobStatus(status: string): string {
  const s = status.toUpperCase();
  if (s === "COMPLETED") return "已完成";
  if (s === "RUNNING") return "运行中";
  if (s === "QUEUED" || s === "PENDING") return "排队中";
  if (s === "FAILED") return "失败";
  return status;
}

export const CopyButton: React.FC<{ text: string; label?: string }> = ({ text, label = "复制" }) => {
  const [copied, setCopied] = useState(false);
  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1400);
    } catch {
      // clipboard blocked
    }
  };
  return (
    <button type="button" className="qv-btn sm" onClick={handleCopy}>
      {copied ? <Check size={12} color="var(--emerald)" /> : <Copy size={12} />}
      <span>{copied ? "已复制" : label}</span>
    </button>
  );
};

export function triggerDownload(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export const JobInspectorDrawer: React.FC<{
  job: CloudJobRecord | null;
  onClose: () => void;
  onReplayed?: () => void;
  onOpenInStudio?: (qasm: string, name: string) => void;
}> = ({ job, onClose, onReplayed, onOpenInStudio }) => {
  const [replaying, setReplaying] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  if (!job) return null;

  const result = job.result ?? {};
  const rawDist = (result.mitigated_probabilities ?? result.probabilities ?? result.counts ?? {}) as Record<string, number>;
  const distEntries = Object.entries(rawDist)
    .map(([label, value]) => ({ label, value: Number(value) }))
    .filter((d) => Number.isFinite(d.value))
    .sort((a, b) => b.value - a.value)
    .slice(0, 12);

  const qasmSource = typeof job.payload?.qasm === "string" ? job.payload.qasm : "";

  const handleReplay = async () => {
    setReplaying(true);
    setStatusMsg("");
    try {
      const next = await replayCloudJob(job.job_id);
      if (next) {
        setStatusMsg(`已重放为新作业 ${next.job_id}`);
        onReplayed?.();
      }
    } finally {
      setReplaying(false);
    }
  };

  const handleExport = async (format: "json" | "csv") => {
    const file = await exportCloudJob(job, format);
    triggerDownload(file.filename, file.content, file.mime);
  };

  return (
    <div className="qv-drawer-backdrop" onClick={onClose}>
      <div className="qv-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="qv-drawer-head">
          <div>
            <div style={{ fontSize: 14, fontWeight: 650 }}>{job.job_name}</div>
            <div className="qv-mono" style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
              {job.job_id} · {job.backend_id}
            </div>
          </div>
          <button type="button" className="qv-icon-btn" onClick={onClose} aria-label="关闭作业详情抽屉">
            <X size={14} />
          </button>
        </div>

        <div className="qv-drawer-body">
          <div className="qv-row" style={{ justifyContent: "space-between" }}>
            <div className="qv-row">
              <StatusPill
                label={formatJobStatus(job.status)}
                tone={job.status === "COMPLETED" ? "emerald" : job.status === "FAILED" ? "rose" : "blue"}
                dot
              />
              <StatusPill label={job.job_type} />
              <StatusPill label={`P${job.priority}`} />
            </div>
            <div className="qv-row">
              <button type="button" className="qv-btn sm primary" disabled={replaying} onClick={handleReplay}>
                <Play size={12} />
                <span>{replaying ? "重放中..." : "重放作业"}</span>
              </button>
              <button type="button" className="qv-btn sm" onClick={() => handleExport("json")}>
                <Download size={12} />
                <span>JSON</span>
              </button>
              <button type="button" className="qv-btn sm" onClick={() => handleExport("csv")}>
                <Download size={12} />
                <span>CSV</span>
              </button>
            </div>
          </div>

          {statusMsg && (
            <div className="qv-mono" style={{ fontSize: 11.5, color: "var(--emerald)" }}>
              {statusMsg}
            </div>
          )}

          <div className="qv-kpi-grid-3">
            <KpiCard label="执行耗时" value={job.elapsed_ms !== undefined ? `${job.elapsed_ms.toFixed(2)} ms` : "—"} inset />
            <KpiCard label="目标仿真架构" value={job.backend_id} inset />
            <KpiCard label="提交时间" value={job.created_at ? job.created_at.slice(11, 19) : "刚刚"} inset />
          </div>

          {distEntries.length > 0 && (
            <div className="qv-card-elevated" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div className="qv-card-title">测量概率分布</div>
              <BarHistogramSvg data={distEntries} height={180} />
            </div>
          )}

          {qasmSource && (
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div className="qv-row" style={{ justifyContent: "space-between" }}>
                <span className="qv-card-title">已提交 OpenQASM 源码</span>
                {onOpenInStudio && (
                  <button
                    type="button"
                    className="qv-btn sm"
                    onClick={() => {
                      onOpenInStudio(qasmSource, job.job_name);
                      onClose();
                    }}
                  >
                    在量子线路 IDE 中打开
                  </button>
                )}
              </div>
              <pre className="qv-code-block">{qasmSource}</pre>
            </div>
          )}

          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <div className="qv-row" style={{ justifyContent: "space-between" }}>
              <span className="qv-card-title">结构化遥测输出</span>
              <CopyButton text={JSON.stringify(result, null, 2)} label="复制 JSON" />
            </div>
            <pre className="qv-code-block" style={{ maxHeight: 240, overflowY: "auto" }}>
              {JSON.stringify(result, null, 2)}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
};
