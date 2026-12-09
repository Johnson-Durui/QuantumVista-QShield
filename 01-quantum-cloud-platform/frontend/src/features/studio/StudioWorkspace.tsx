import React, { useEffect, useMemo, useState } from "react";
import { Activity, ArrowLeftRight, Play, Save, Send, Sparkles, Trash2 } from "lucide-react";
import { useWorkspace } from "../../store/WorkspaceContext";
import { CircuitOp, NoiseCompareResponse, TranspilerInspectResponse } from "../../types/cloud";
import {
  openQasmToOps,
  opsToOpenQasm2,
  simulateCircuitTimeline,
} from "../../engine/quantumCore";
import {
  compareNoiseSimulation,
  createSavedCircuit,
  deleteSavedCircuit,
  inspectTranspilerPipeline,
  submitCloudJob,
  updateSavedCircuit,
} from "../../engine/apiClient";
import { CircuitCanvas } from "./CircuitCanvas";
import { QasmCodeEditor } from "./QasmCodeEditor";
import { TranspilerInspector, StudioNoiseParams } from "./TranspilerInspector";
import { FrameworkConvertModal } from "./FrameworkConvertModal";

export const StudioWorkspace: React.FC = () => {
  const {
    theme,
    activeBackend,
    activeBackendId,
    setActiveBackendId,
    fleet,
    savedCircuits,
    activeCircuitId,
    activeCircuitName,
    activeQasm,
    setActiveCircuit,
    setActiveQasm,
    refreshCircuits,
    refreshJobs,
  } = useWorkspace();

  const [numQubits, setNumQubits] = useState(4);
  const [ops, setOps] = useState<CircuitOp[]>([]);
  const [history, setHistory] = useState<CircuitOp[][]>([]);
  const [future, setFuture] = useState<CircuitOp[][]>([]);
  const [parseError, setParseError] = useState("");

  const [optLevel, setOptLevel] = useState(3);
  const [enableZx, setEnableZx] = useState(true);
  const [inspectorTab, setInspectorTab] = useState<"transpiler" | "statevector" | "noise">("transpiler");

  const [inspectData, setInspectData] = useState<TranspilerInspectResponse | null>(null);
  const [noiseParams, setNoiseParams] = useState<StudioNoiseParams>({
    t1_us: 110,
    t2_us: 75,
    gate_1q_pct: 0.1,
    gate_2q_pct: 1.5,
    readout_pct: 1.5,
    enable_zne: true,
  });
  const [noiseResult, setNoiseResult] = useState<NoiseCompareResponse | null>(null);
  const [noiseError, setNoiseError] = useState("");
  const [convertOpen, setConvertOpen] = useState(false);

  const [busyAction, setBusyAction] = useState<string>("");
  const [toastMsg, setToastMsg] = useState<string>("");
  const [saveAsOpen, setSaveAsOpen] = useState(false);
  const [saveAsName, setSaveAsName] = useState("");

  useEffect(() => {
    try {
      const parsed = openQasmToOps(activeQasm);
      setNumQubits(parsed.numQubits);
      setOps(parsed.ops);
      setParseError("");
    } catch (err) {
      setParseError(err instanceof Error ? err.message : "语法解析错误");
    }
  }, [activeCircuitId]);

  useEffect(() => {
    inspectTranspilerPipeline({
      qasm: activeQasm,
      backend_id: activeBackendId,
      opt_level: optLevel,
      enable_zx: enableZx,
    }).then(setInspectData);
  }, [activeBackendId, optLevel, enableZx]);

  const snapshot = useMemo(() => {
    const timeline = simulateCircuitTimeline(numQubits, ops);
    return timeline[timeline.length - 1];
  }, [numQubits, ops]);

  const commitOps = (nextOps: CircuitOp[], nextQubits = numQubits) => {
    setHistory((h) => [...h.slice(-24), ops]);
    setFuture([]);
    setOps(nextOps);
    setNumQubits(nextQubits);
    const nextQasm = opsToOpenQasm2(nextQubits, nextOps);
    setActiveQasm(nextQasm);
    setParseError("");
  };

  const handleCodeEdit = (nextCode: string) => {
    setActiveQasm(nextCode);
    try {
      const parsed = openQasmToOps(nextCode);
      setNumQubits(parsed.numQubits);
      setOps(parsed.ops);
      setParseError("");
    } catch (err) {
      setParseError(err instanceof Error ? err.message : "OpenQASM 语法错误");
    }
  };

  const handleUndo = () => {
    if (history.length === 0) return;
    const prev = history[history.length - 1];
    setHistory((h) => h.slice(0, -1));
    setFuture((f) => [ops, ...f]);
    setOps(prev);
    setActiveQasm(opsToOpenQasm2(numQubits, prev));
  };

  const handleRedo = () => {
    if (future.length === 0) return;
    const next = future[0];
    setFuture((f) => f.slice(1));
    setHistory((h) => [...h, ops]);
    setOps(next);
    setActiveQasm(opsToOpenQasm2(numQubits, next));
  };

  const handleSelectSaved = (id: string) => {
    const found = savedCircuits.find((c) => c.id === id);
    if (!found) return;
    setActiveCircuit({ id: found.id, name: found.name, qasm: found.qasm, backend_id: found.backend_id });
    setToastMsg(`已载入线路「${found.name}」`);
  };

  const handleSave = async () => {
    setBusyAction("save");
    try {
      const existing = savedCircuits.find((c) => c.id === activeCircuitId);
      if (existing) {
        await updateSavedCircuit(existing.id, {
          name: activeCircuitName,
          qasm: activeQasm,
          backend_id: activeBackendId,
        });
        setToastMsg(`已保存修改至「${activeCircuitName}」`);
      } else {
        const created = await createSavedCircuit({
          name: activeCircuitName || "未命名量子线路",
          description: "创建于 QuantumVista Studio 量子线路 IDE",
          qasm: activeQasm,
          backend_id: activeBackendId,
          tags: ["studio"],
        });
        setActiveCircuit({ id: created.id, name: created.name, qasm: created.qasm });
        setToastMsg(`已新建项目「${created.name}」`);
      }
      await refreshCircuits();
    } finally {
      setBusyAction("");
    }
  };

  const handleSaveAs = async () => {
    const name = saveAsName.trim();
    if (!name) return;
    setBusyAction("saveAs");
    try {
      const created = await createSavedCircuit({
        name,
        description: "另存自 QuantumVista Studio 量子线路 IDE",
        qasm: activeQasm,
        backend_id: activeBackendId,
        tags: ["studio"],
      });
      setActiveCircuit({ id: created.id, name: created.name, qasm: created.qasm });
      await refreshCircuits();
      setSaveAsOpen(false);
      setSaveAsName("");
      setToastMsg(`已另存为「${created.name}」`);
    } finally {
      setBusyAction("");
    }
  };

  const handleDeleteCircuit = async () => {
    if (!activeCircuitId || savedCircuits.length <= 1) return;
    setBusyAction("delete");
    try {
      await deleteSavedCircuit(activeCircuitId);
      await refreshCircuits();
      const next = savedCircuits.find((c) => c.id !== activeCircuitId);
      if (next) setActiveCircuit({ id: next.id, name: next.name, qasm: next.qasm });
      setToastMsg("已删除线路项目");
    } finally {
      setBusyAction("");
    }
  };

  const handleCompile = async () => {
    setBusyAction("compile");
    try {
      const res = await inspectTranspilerPipeline({
        qasm: activeQasm,
        backend_id: activeBackendId,
        opt_level: optLevel,
        enable_zx: enableZx,
      });
      setInspectData(res);
      setInspectorTab("transpiler");
      setToastMsg(`已在 ${activeBackend.title} (O${optLevel}) 完成编译 · 预估保真度 ${(res.estimated_fidelity * 100).toFixed(2)}%`);
    } finally {
      setBusyAction("");
    }
  };

  const handleRunNoiseCompare = async (overrideParams?: StudioNoiseParams) => {
    const p = overrideParams ?? noiseParams;
    setBusyAction("noise");
    setNoiseError("");
    setInspectorTab("noise");
    try {
      const res = await compareNoiseSimulation({
        qasm: activeQasm,
        shots: 1024,
        t1_us: p.t1_us,
        t2_us: p.t2_us,
        gate_1q_error: +(p.gate_1q_pct / 100).toFixed(5),
        gate_2q_error: +(p.gate_2q_pct / 100).toFixed(5),
        readout_error: +(p.readout_pct / 100).toFixed(5),
        enable_zne: p.enable_zne,
      });
      setNoiseResult(res);
      setToastMsg(
        `噪声与 ZNE 对比完成 · 含噪 ${(res.metrics.noisy_hellinger_fidelity * 100).toFixed(1)}% -> ZNE ${(res.metrics.zne_hellinger_fidelity * 100).toFixed(1)}% (${res.metrics.zne_error_reduction_factor.toFixed(2)}x)`
      );
    } catch (err) {
      setNoiseError(err instanceof Error ? err.message : "三路含噪对比执行失败");
    } finally {
      setBusyAction("");
    }
  };

  const handleSubmitJob = async () => {
    setBusyAction("job");
    try {
      await submitCloudJob({
        job_type: "CIRCUIT_QASM",
        job_name: activeCircuitName || "studio_circuit",
        backend_id: activeBackendId,
        priority: 8,
        opt_level: optLevel,
        shots: 1024,
        qasm: activeQasm,
      });
      await refreshJobs();
      setToastMsg(`已提交仿真作业「${activeCircuitName}」至 ${activeBackend.title}`);
    } finally {
      setBusyAction("");
    }
  };

  return (
    <div className="qv-container">
      {/* 紧凑工程工具栏 */}
      <div className="qv-card" style={{ padding: "10px 14px", gap: 10 }}>
        <div className="qv-row" style={{ justifyContent: "space-between" }}>
          <div className="qv-row" style={{ gap: 6 }}>
            <select
              aria-label="已保存线路选择器"
              className="qv-select"
              style={{ minWidth: 215, fontWeight: 550 }}
              value={activeCircuitId}
              onChange={(e) => handleSelectSaved(e.target.value)}
            >
              {savedCircuits.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>

            <button type="button" className="qv-btn sm" disabled={busyAction === "save"} onClick={handleSave}>
              <Save size={12} />
              <span>保存</span>
            </button>
            <button type="button" className="qv-btn sm" onClick={() => setSaveAsOpen((v) => !v)}>
              <span>另存为</span>
            </button>
            <button
              type="button"
              className="qv-btn sm"
              disabled={savedCircuits.length <= 1 || busyAction === "delete"}
              onClick={handleDeleteCircuit}
              title="删除当前线路项目"
            >
              <Trash2 size={12} />
            </button>
            <button
              type="button"
              className="qv-btn sm"
              onClick={() => setConvertOpen(true)}
              title="一键转换为 OpenQASM 3.0 / Qiskit / Cirq / PennyLane 代码并验证等价性"
            >
              <ArrowLeftRight size={12} />
              <span>多框架互转</span>
            </button>
          </div>

          <div className="qv-row" style={{ gap: 6 }}>
            <select
              aria-label="目标仿真架构"
              className="qv-select"
              style={{ height: 28, fontSize: 11.5 }}
              value={activeBackendId}
              onChange={(e) => setActiveBackendId(e.target.value)}
            >
              {Object.values(fleet).map((b) => (
                <option key={b.backend_id} value={b.backend_id}>
                  {b.title}
                </option>
              ))}
            </select>

            <div className="qv-tabs" role="group" aria-label="编译优化等级">
              {[0, 1, 2, 3].map((lvl) => (
                <button
                  key={lvl}
                  type="button"
                  className={`qv-tab ${optLevel === lvl ? "active" : ""}`}
                  style={{ height: 22, padding: "0 8px", fontFamily: "var(--font-mono)" }}
                  onClick={() => setOptLevel(lvl)}
                >
                  O{lvl}
                </button>
              ))}
            </div>

            <label className="qv-row" style={{ fontSize: 11.5, gap: 4, cursor: "pointer", padding: "0 4px" }}>
              <input type="checkbox" checked={enableZx} onChange={(e) => setEnableZx(e.target.checked)} />
              <span>ZX 优化</span>
            </label>
          </div>
        </div>

        {saveAsOpen && (
          <div className="qv-row" style={{ paddingTop: 4, borderTop: "1px solid var(--border-hairline)" }}>
            <input
              className="qv-input"
              style={{ width: 240 }}
              placeholder="输入新线路项目名称..."
              value={saveAsName}
              onChange={(e) => setSaveAsName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSaveAs()}
            />
            <button type="button" className="qv-btn sm primary" onClick={handleSaveAs}>
              确认创建
            </button>
            <button type="button" className="qv-btn sm" onClick={() => setSaveAsOpen(false)}>
              取消
            </button>
          </div>
        )}

        <div className="qv-row" style={{ justifyContent: "space-between", paddingTop: 4, borderTop: "1px solid var(--border-hairline)" }}>
          <div className="qv-row" style={{ gap: 6 }}>
            <button type="button" className="qv-btn primary" disabled={busyAction === "compile"} onClick={handleCompile}>
              <Sparkles size={13} />
              <span>{busyAction === "compile" ? "编译中..." : "编译并检视"}</span>
            </button>
            <button type="button" className="qv-btn" onClick={() => setInspectorTab("statevector")}>
              <Play size={13} />
              <span>态矢预览</span>
            </button>
            <button
              type="button"
              className="qv-btn"
              disabled={busyAction === "noise"}
              onClick={() => handleRunNoiseCompare()}
            >
              <Activity size={13} />
              <span>{busyAction === "noise" ? "三路对比中..." : "噪声与 ZNE 对比"}</span>
            </button>
            <button type="button" className="qv-btn" disabled={busyAction === "job"} onClick={handleSubmitJob}>
              <Send size={13} />
              <span>{busyAction === "job" ? "提交中..." : "提交作业"}</span>
            </button>
          </div>

          {toastMsg && (
            <span className="qv-mono" style={{ fontSize: 11.5, color: "var(--emerald)" }}>
              {toastMsg}
            </span>
          )}
        </div>
      </div>

      {/* 左右分栏 IDE */}
      <div className="qv-grid-studio">
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <section className="qv-card">
            <div className="qv-card-head">
              <span className="qv-card-title">交互式线路编排器</span>
              <span className="qv-card-subtitle">点击门追加至当前导线、拖放至任意导线，或点击已有门移除</span>
            </div>
            <CircuitCanvas
              numQubits={numQubits}
              ops={ops}
              canUndo={history.length > 0}
              canRedo={future.length > 0}
              onChangeNumQubits={(n) => commitOps(ops.filter((o) => [...o.controls, ...o.targets].every((q) => q < n)), n)}
              onChangeOps={(next) => commitOps(next)}
              onUndo={handleUndo}
              onRedo={handleRedo}
              onClear={() => commitOps([])}
            />
          </section>

          <section className="qv-card">
            <QasmCodeEditor
              code={activeQasm}
              parseError={parseError}
              gateCount={ops.length}
              numQubits={numQubits}
              onChange={handleCodeEdit}
            />
          </section>
        </div>

        <TranspilerInspector
          backend={activeBackend}
          theme={theme}
          inspectData={inspectData}
          snapshot={snapshot}
          noiseParams={noiseParams}
          onChangeNoiseParams={setNoiseParams}
          noiseResult={noiseResult}
          noiseError={noiseError}
          runningNoise={busyAction === "noise"}
          onRunNoiseCompare={handleRunNoiseCompare}
          activeTab={inspectorTab}
          onChangeTab={setInspectorTab}
        />
      </div>

      <FrameworkConvertModal
        open={convertOpen}
        sourceQasm={activeQasm}
        circuitName={activeCircuitName}
        onClose={() => setConvertOpen(false)}
      />
    </div>
  );
};
