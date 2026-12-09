import React from "react";
import {
  Activity,
  Bitcoin,
  ChevronLeft,
  ChevronRight,
  Cpu,
  GitBranch,
  Grid3x3,
  Layers,
  LucideIcon,
  Server,
} from "lucide-react";
import { useWorkspace } from "../../store/WorkspaceContext";
import { WorkspaceId } from "../../types/cloud";

const NAV_ITEMS: Array<{
  id: WorkspaceId;
  label: string;
  sub: string;
  icon: LucideIcon;
}> = [
  { id: "overview", label: "仿真架构总览", sub: "拓扑噪声模型与 ZNE", icon: Server },
  { id: "studio", label: "量子线路 IDE", sub: "编排、编译与多框架互转", icon: GitBranch },
  { id: "runtime", label: "Runtime V2 与作业", sub: "PUB 批处理与台账", icon: Layers },
  { id: "qec", label: "FTQC 容错纠错", sub: "表面码、qLDPC 与 GKP", icon: Grid3x3 },
  { id: "solvers", label: "高性能求解器", sub: "CSV 业务数据与 47 引擎", icon: Cpu },
  { id: "cryptanalysis", label: "量子破译与比特币 FTQC", sub: "Shor ECDLP · Grover PoW · 600s", icon: Bitcoin },
  { id: "system", label: "系统诊断与 SDK", sub: "26 内核矩阵与代码生成", icon: Activity },
];

export const Sidebar: React.FC = () => {
  const {
    activeWorkspace,
    setActiveWorkspace,
    sidebarCollapsed,
    toggleSidebar,
    doctor,
    activeBackend,
  } = useWorkspace();

  return (
    <aside className={`qv-sidebar ${sidebarCollapsed ? "collapsed" : ""}`}>
      <div className="qv-nav-list">
        {!sidebarCollapsed && <div className="qv-nav-heading">工作区</div>}
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeWorkspace === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`qv-nav-item ${active ? "active" : ""}`}
              onClick={() => setActiveWorkspace(item.id)}
              title={sidebarCollapsed ? `${item.label} — ${item.sub}` : undefined}
            >
              <Icon size={16} />
              {!sidebarCollapsed && (
                <div className="qv-nav-meta">
                  <span className="qv-nav-title">{item.label}</span>
                  <span className="qv-nav-sub">{item.sub}</span>
                </div>
              )}
            </button>
          );
        })}
      </div>

      <div className="qv-sidebar-footer">
        {!sidebarCollapsed && (
          <>
            <div className="qv-sidebar-stat">
              <span>C++20 内核</span>
              <span className="qv-mono" style={{ color: "var(--emerald)" }}>
                {doctor ? `${doctor.symbols_loaded}/${doctor.symbols_total}` : "26/26"}
              </span>
            </div>
            <div className="qv-sidebar-stat">
              <span>仿真架构</span>
              <span className="qv-mono" style={{ color: "var(--text-secondary)" }}>
                {activeBackend.num_qubits}Q · {(activeBackend.summary.avg_2q_fidelity * 100).toFixed(2)}%
              </span>
            </div>
          </>
        )}

        <button
          type="button"
          className="qv-btn ghost"
          onClick={toggleSidebar}
          style={{ width: "100%", justifyContent: sidebarCollapsed ? "center" : "space-between" }}
          title={sidebarCollapsed ? "展开导航栏" : "收起侧栏"}
        >
          {!sidebarCollapsed && <span style={{ fontSize: 11.5 }}>收起侧栏</span>}
          {sidebarCollapsed ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
        </button>
      </div>
    </aside>
  );
};
