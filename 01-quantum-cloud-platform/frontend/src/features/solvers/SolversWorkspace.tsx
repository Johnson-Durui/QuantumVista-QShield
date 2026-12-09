import React, { useEffect, useMemo, useState } from "react";
import { Cpu, FileSpreadsheet, Play, Search } from "lucide-react";
import { useWorkspace } from "../../store/WorkspaceContext";
import { SolverDomainId } from "../../types/cloud";
import { SOLVER_DOMAINS } from "../../engine/solverCatalogData";
import { runAdvancedSolver } from "../../engine/apiClient";
import { StatusPill } from "../../components/ui/Primitives";
import { SolverResultVisualizer } from "./SolverResultVisualizer";
import { BusinessSolversWorkbench } from "./BusinessSolversWorkbench";

export const SolversWorkspace: React.FC = () => {
  const { solverCatalog, selectedSolverMode, setSelectedSolverMode, solverJumpSeq } = useWorkspace();

  const [viewMode, setViewMode] = useState<"business" | "catalog">("business");

  const activeSolver = useMemo(
    () => solverCatalog.find((s) => s.mode === selectedSolverMode) ?? solverCatalog[0],
    [solverCatalog, selectedSolverMode]
  );

  const [domain, setDomain] = useState<SolverDomainId>(activeSolver?.domain ?? "chemistry");
  const [search, setSearch] = useState("");
  const [paramValues, setParamValues] = useState<Record<string, any>>({});
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<Record<string, any> | null>(null);
  const [elapsedMs, setElapsedMs] = useState<number | null>(null);

  useEffect(() => {
    if (solverJumpSeq > 0) {
      setViewMode("catalog");
    }
  }, [solverJumpSeq]);

  useEffect(() => {
    if (!activeSolver) return;
    setDomain(activeSolver.domain);
    const defaults: Record<string, any> = {};
    activeSolver.params.forEach((p) => {
      defaults[p.name] = p.default;
    });
    setParamValues(defaults);
    setResult(null);
    setElapsedMs(null);
  }, [activeSolver?.mode]);

  const filteredSolvers = useMemo(() => {
    const q = search.trim().toLowerCase();
    return solverCatalog.filter((s) => {
      if (!q && s.domain !== domain) return false;
      if (q && !s.title.toLowerCase().includes(q) && !s.mode.toLowerCase().includes(q) && !s.summary.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [solverCatalog, domain, search]);

  const handleRunSolver = async () => {
    if (!activeSolver) return;
    setRunning(true);
    const t0 = performance.now();
    try {
      const out = await runAdvancedSolver(activeSolver.mode, paramValues);
      setResult(out);
      setElapsedMs(performance.now() - t0);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="qv-container">
      <div className="qv-page-head">
        <div>
          <h1 className="qv-page-title">高性能求解器与真实业务优化</h1>
          <p className="qv-page-desc">
            支持导入真实业务 CSV / JSON 数据求解投资组合、物流路径与加权图最大割，并集成 {solverCatalog.length} 个 C++20 量子化学、金融优化、多体张量与误差缓解引擎。
          </p>
        </div>

        <div className="qv-tabs" role="tablist" aria-label="求解器工作模式切换">
          <button
            type="button"
            className={`qv-tab ${viewMode === "business" ? "active" : ""}`}
            onClick={() => setViewMode("business")}
          >
            <FileSpreadsheet size={13} />
            <span>真实业务数据求解 (CSV / JSON)</span>
          </button>
          <button
            type="button"
            className={`qv-tab ${viewMode === "catalog" ? "active" : ""}`}
            onClick={() => setViewMode("catalog")}
          >
            <Cpu size={13} />
            <span>科学计算引擎目录 ({solverCatalog.length})</span>
          </button>
        </div>
      </div>

      {viewMode === "business" ? (
        <BusinessSolversWorkbench />
      ) : (
        <>
          {/* 4 大纯计算垂直领域切换栏 */}
          <div className="qv-row" style={{ justifyContent: "space-between" }}>
            <div className="qv-tabs" style={{ width: "fit-content", maxWidth: "100%", overflowX: "auto" }}>
              {SOLVER_DOMAINS.map((d) => {
                const count = solverCatalog.filter((s) => s.domain === d.id).length;
                return (
                  <button
                    key={d.id}
                    type="button"
                    className={`qv-tab ${domain === d.id ? "active" : ""}`}
                    onClick={() => {
                      setDomain(d.id);
                      setSearch("");
                      const first = solverCatalog.find((s) => s.domain === d.id);
                      if (first) setSelectedSolverMode(first.mode);
                    }}
                  >
                    <span>{d.shortLabel}</span>
                    <span className="qv-mono" style={{ fontSize: 10.5, opacity: 0.7 }}>
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>
            <StatusPill label={`4 大纯计算领域 · ${solverCatalog.length} 个生产模式`} tone="blue" />
          </div>

          {/* 主从详情工程目录 */}
          <div className="qv-grid-side-main">
            <aside className="qv-card" style={{ padding: 12, gap: 10, maxHeight: 740 }}>
              <div style={{ position: "relative" }}>
                <Search size={13} color="var(--text-muted)" style={{ position: "absolute", left: 9, top: 8.5 }} />
                <input
                  className="qv-input"
                  style={{ width: "100%", paddingLeft: 28 }}
                  placeholder={`搜索全部 ${solverCatalog.length} 个纯计算引擎...`}
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 4, overflowY: "auto", paddingRight: 2 }}>
                {filteredSolvers.map((s) => {
                  const active = s.mode === activeSolver?.mode;
                  return (
                    <button
                      key={s.mode}
                      type="button"
                      onClick={() => setSelectedSolverMode(s.mode)}
                      style={{
                        textAlign: "left",
                        padding: "9px 10px",
                        borderRadius: "var(--radius-sm)",
                        border: `1px solid ${active ? "var(--border-accent)" : "transparent"}`,
                        background: active ? "var(--bg-active)" : "transparent",
                        cursor: "pointer",
                        display: "flex",
                        flexDirection: "column",
                        gap: 3,
                      }}
                    >
                      <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--text-primary)" }}>{s.title}</div>
                      <div className="qv-row" style={{ justifyContent: "space-between", fontSize: 10.5, color: "var(--text-muted)" }}>
                        <span className="qv-mono">{s.engine}</span>
                        <span className="qv-mono">{s.qubits_label}</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </aside>

            {/* 右侧执行与可视化面板 */}
            <section style={{ display: "flex", flexDirection: "column", gap: 16, minWidth: 0 }}>
              {activeSolver && (
                <div className="qv-card">
                  <div className="qv-card-head">
                    <div>
                      <div className="qv-card-title">
                        <Cpu size={15} color="var(--accent-bright)" />
                        <span>{activeSolver.title}</span>
                      </div>
                      <div className="qv-card-subtitle" style={{ marginTop: 2 }}>
                        {activeSolver.summary}
                      </div>
                    </div>
                    <div className="qv-row" style={{ gap: 6 }}>
                      <StatusPill label={activeSolver.engine} tone="blue" />
                      <StatusPill label={activeSolver.qubits_label} />
                    </div>
                  </div>

                  <div className="qv-card-elevated" style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                    <div className="qv-row" style={{ gap: 12 }}>
                      {activeSolver.params.length === 0 ? (
                        <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                          采用生产默认参数 · 模式标识: <code className="qv-mono">{activeSolver.mode}</code>
                        </span>
                      ) : (
                        activeSolver.params.map((p) => (
                          <label key={p.name} style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11, color: "var(--text-secondary)" }}>
                            <span>{p.label}</span>
                            {p.type === "select" ? (
                              <select
                                className="qv-select qv-mono"
                                value={String(paramValues[p.name] ?? p.default)}
                                onChange={(e) => setParamValues((prev) => ({ ...prev, [p.name]: e.target.value }))}
                              >
                                {(p.options ?? []).map((opt) => (
                                  <option key={opt} value={opt}>
                                    {opt}
                                  </option>
                                ))}
                              </select>
                            ) : (
                              <input
                                type="number"
                                className="qv-input qv-mono"
                                style={{ width: 112 }}
                                min={p.min}
                                max={p.max}
                                step={p.step ?? 1}
                                value={Number(paramValues[p.name] ?? p.default)}
                                onChange={(e) => setParamValues((prev) => ({ ...prev, [p.name]: Number(e.target.value) }))}
                              />
                            )}
                          </label>
                        ))
                      )}
                    </div>

                    <div className="qv-row">
                      {elapsedMs !== null && (
                        <span className="qv-mono" style={{ fontSize: 11.5, color: "var(--emerald)" }}>
                          {elapsedMs.toFixed(1)} ms
                        </span>
                      )}
                      <button type="button" className="qv-btn primary" disabled={running} onClick={handleRunSolver}>
                        <Play size={13} />
                        <span>{running ? "求解计算中..." : "运行求解器"}</span>
                      </button>
                    </div>
                  </div>

                  {result ? (
                    <SolverResultVisualizer mode={activeSolver.mode} data={result} />
                  ) : (
                    <div style={{ padding: "36px 16px", textAlign: "center", color: "var(--text-muted)" }}>
                      调整上方参数后点击「运行求解器」，在 C++20/Python 算力集群上实时执行 <code className="qv-mono">{activeSolver.mode}</code>。
                    </div>
                  )}
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
};
