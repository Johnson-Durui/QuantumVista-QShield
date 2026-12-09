import React from "react";
import { Cpu, Moon, Search, Sun } from "lucide-react";
import { useWorkspace } from "../../store/WorkspaceContext";
import { WorkspaceId } from "../../types/cloud";

const WORKSPACE_LABELS: Record<WorkspaceId, string> = {
  overview: "仿真架构总览",
  studio: "量子线路 IDE",
  runtime: "Runtime V2 与作业",
  qec: "FTQC 容错纠错",
  solvers: "高性能求解器",
  cryptanalysis: "量子破译与比特币 FTQC",
  system: "系统诊断与 SDK",
};

export const Topbar: React.FC = () => {
  const {
    theme,
    toggleTheme,
    activeWorkspace,
    setActiveWorkspace,
    activeBackendId,
    setActiveBackendId,
    fleet,
    backendOnline,
    wsConnected,
    setCommandOpen,
  } = useWorkspace();

  const backends = Object.values(fleet);

  return (
    <header className="qv-topbar">
      <div className="qv-topbar-left">
        <button
          type="button"
          className="qv-brand-btn"
          onClick={() => setActiveWorkspace("overview")}
          title="返回仿真架构总览"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <rect x="2.5" y="2.5" width="19" height="19" rx="4.5" stroke="var(--accent)" strokeWidth="1.8" />
            <circle cx="8.5" cy="8.5" r="2" fill="var(--accent)" />
            <circle cx="15.5" cy="15.5" r="2" fill="var(--accent)" />
            <circle cx="15.5" cy="8.5" r="1.5" stroke="var(--text-primary)" strokeWidth="1.5" />
            <circle cx="8.5" cy="15.5" r="1.5" stroke="var(--text-primary)" strokeWidth="1.5" />
            <path d="M10.2 10.2L13.8 13.8M10 8.5H14M8.5 10V14" stroke="var(--accent)" strokeWidth="1.3" />
          </svg>
          <span className="qv-brand-name">QuantumVista Studio</span>
          <span className="qv-version-badge">v9.0</span>
        </button>

        <span className="qv-breadcrumb-sep">/</span>
        <span className="qv-breadcrumb-label">{WORKSPACE_LABELS[activeWorkspace]}</span>
      </div>

      <div className="qv-topbar-right">
        <label className="qv-backend-select-wrap" title="全局目标仿真架构与噪声模型 (跨工作区共享)">
          <Cpu size={13} color="var(--text-muted)" />
          <select
            aria-label="当前仿真架构"
            className="qv-backend-select"
            value={activeBackendId}
            onChange={(e) => setActiveBackendId(e.target.value)}
          >
            {backends.map((b) => (
              <option key={b.backend_id} value={b.backend_id}>
                {b.title} ({b.num_qubits}Q)
              </option>
            ))}
          </select>
        </label>

        <button
          type="button"
          className="qv-cmd-trigger"
          onClick={() => setCommandOpen(true)}
          title="打开全局命令面板 (Ctrl+K)"
        >
          <Search size={13} />
          <span>命令面板</span>
          <span className="qv-kbd">Ctrl+K</span>
        </button>

        <div
          className="qv-status-chip"
          title={
            backendOnline
              ? wsConnected
                ? "FastAPI 云网关与 /ws/jobs 实时流已连接"
                : "FastAPI 云网关在线 (HTTP 轮询)"
              : "浏览器本地离线回退模式"
          }
        >
          <span className={`qv-dot ${backendOnline ? "online" : "warn"}`} />
          <span>{backendOnline ? (wsConnected ? "在线 WS" : "网关在线") : "本地模式"}</span>
        </div>

        <button
          type="button"
          className="qv-icon-btn"
          onClick={toggleTheme}
          title={theme === "dark" ? "切换浅色主题" : "切换深色主题"}
          aria-label={theme === "dark" ? "切换浅色主题" : "切换深色主题"}
        >
          {theme === "dark" ? <Sun size={14} /> : <Moon size={14} />}
        </button>
      </div>
    </header>
  );
};
