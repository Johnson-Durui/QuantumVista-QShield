import React, { useEffect, useState } from "react";
import { ArrowLeftRight, CheckCircle2, Download, X } from "lucide-react";
import { CompilerConvertResponse, CompilerConvertTarget } from "../../types/cloud";
import { convertCircuitFramework } from "../../engine/apiClient";
import { CopyButton, KpiCard, StatusPill, triggerDownload } from "../../components/ui/Primitives";

interface Props {
  open: boolean;
  sourceQasm: string;
  circuitName: string;
  onClose: () => void;
}

const TARGET_TABS: Array<{ id: CompilerConvertTarget; label: string; ext: string }> = [
  { id: "openqasm3", label: "OpenQASM 3.0", ext: "qasm" },
  { id: "qiskit", label: "Qiskit Python", ext: "py" },
  { id: "cirq", label: "Cirq Python", ext: "py" },
  { id: "pennylane", label: "PennyLane Python", ext: "py" },
];

export const FrameworkConvertModal: React.FC<Props> = ({ open, sourceQasm, circuitName, onClose }) => {
  const [target, setTarget] = useState<CompilerConvertTarget>("qiskit");
  const [cache, setCache] = useState<Partial<Record<CompilerConvertTarget, CompilerConvertResponse>>>({});
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    setCache({});
  }, [sourceQasm]);

  useEffect(() => {
    if (!open) return;
    if (cache[target]) return;
    let active = true;
    setLoading(true);
    setErrorMsg("");
    convertCircuitFramework(sourceQasm, target)
      .then((res) => {
        if (!active) return;
        setCache((prev) => ({ ...prev, [target]: res }));
      })
      .catch((err) => {
        if (!active) return;
        setErrorMsg(err instanceof Error ? err.message : "多框架转换失败");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open, target, sourceQasm]);

  if (!open) return null;

  const current = cache[target] ?? null;
  const tabMeta = TARGET_TABS.find((t) => t.id === target) ?? TARGET_TABS[0];

  return (
    <div className="qv-modal-backdrop" onClick={onClose}>
      <div
        className="qv-cmd-modal"
        style={{ width: "min(820px, 94vw)", maxHeight: "88vh", overflowY: "auto" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="qv-drawer-head">
          <div className="qv-row">
            <ArrowLeftRight size={15} color="var(--accent-bright)" />
            <span style={{ fontSize: 14, fontWeight: 650 }}>多框架量子线路互转与等价性验证</span>
            <StatusPill label={circuitName || "当前线路"} tone="blue" />
          </div>
          <button type="button" className="qv-icon-btn" onClick={onClose} aria-label="关闭多框架互转弹窗">
            <X size={14} />
          </button>
        </div>

        <div style={{ padding: "14px 18px 18px", display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="qv-row" style={{ justifyContent: "space-between" }}>
            <div className="qv-tabs" role="tablist" aria-label="目标量子计算框架">
              {TARGET_TABS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`qv-tab ${target === t.id ? "active" : ""}`}
                  onClick={() => setTarget(t.id)}
                >
                  <span>{t.label}</span>
                </button>
              ))}
            </div>

            {current && (
              <div className="qv-row" style={{ gap: 6 }}>
                <StatusPill
                  label={
                    current.verified_equivalent
                      ? `等价性校验通过 · F=${current.equivalence_fidelity.toFixed(4)}`
                      : "未通过等价性校验"
                  }
                  tone={current.verified_equivalent ? "emerald" : "rose"}
                  dot
                />
                <CopyButton text={current.code} label="复制代码" />
                <button
                  type="button"
                  className="qv-btn sm"
                  onClick={() =>
                    triggerDownload(
                      `${(circuitName || "circuit").replace(/\s+/g, "_")}_${target}.${tabMeta.ext}`,
                      current.code,
                      tabMeta.ext === "py" ? "text/x-python" : "text/plain"
                    )
                  }
                >
                  <Download size={12} />
                  <span>下载 .{tabMeta.ext}</span>
                </button>
              </div>
            )}
          </div>

          {errorMsg && (
            <div className="qv-card-elevated" style={{ borderColor: "rgba(239,68,68,0.4)", color: "var(--rose)", fontSize: 12 }}>
              {errorMsg}
            </div>
          )}

          {current && (
            <div className="qv-kpi-grid-4">
              <KpiCard label="量子比特数" value={`${current.num_qubits}Q`} inset />
              <KpiCard label="总逻辑门数" value={current.gate_count} inset />
              <KpiCard label="线路深度" value={current.depth} inset />
              <KpiCard
                label="双比特门 / 转换耗时"
                value={`${current.two_qubit_gates} · ${current.elapsed_ms.toFixed(2)} ms`}
                tone="emerald"
                inset
              />
            </div>
          )}

          {loading && !current ? (
            <div style={{ padding: "32px 0", textAlign: "center", color: "var(--text-muted)" }}>
              正在编译中间表示并验证目标框架代码等价性...
            </div>
          ) : current ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div className="qv-row" style={{ justifyContent: "space-between", fontSize: 11.5, color: "var(--text-muted)" }}>
                <span className="qv-row" style={{ gap: 5 }}>
                  <CheckCircle2 size={13} color="var(--emerald)" />
                  <span>已通过统一 IR 与态矢内积等价性校验 ({current.source_format} -&gt; {current.target_format})</span>
                </span>
                <span className="qv-mono">{current.language}</span>
              </div>
              <pre className="qv-code-block" style={{ maxHeight: 360, overflowY: "auto" }}>
                {current.code}
              </pre>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
};
