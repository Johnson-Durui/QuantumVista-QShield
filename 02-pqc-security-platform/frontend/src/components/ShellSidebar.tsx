import React from "react";
import {
  Award,
  Bitcoin,
  Cpu,
  ExternalLink,
  FileSearch,
  KeyRound,
  Lock,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
} from "lucide-react";
import type { WorkbenchId } from "./ShellTopbar";

interface NavItemDef {
  id: WorkbenchId;
  title: string;
  subtitle: string;
  icon: React.ReactNode;
}

const NAV_ITEMS: NavItemDef[] = [
  {
    id: "overview",
    title: "安全态势与合规",
    subtitle: "就绪度 / Mosca 风险",
    icon: <ShieldCheck size={16} />,
  },
  {
    id: "scanner",
    title: "CBOM 资产扫描",
    subtitle: "代码库 / 配置 / 证书",
    icon: <FileSearch size={16} />,
  },
  {
    id: "kms",
    title: "PQC 密钥托管",
    subtitle: "轮换 / 吊销 / 审计链",
    icon: <KeyRound size={16} />,
  },
  {
    id: "gateway",
    title: "混合加解密网关",
    subtitle: "信封加密 / 签章 / TLS",
    icon: <Lock size={16} />,
  },
  {
    id: "pki",
    title: "PQC PKI 证书中心",
    subtitle: "三级信任链 / CRL",
    icon: <Award size={16} />,
  },
  {
    id: "diagnostics",
    title: "C++20 内核与 SDK",
    subtitle: "吞吐压测 / 威胁估算",
    icon: <Cpu size={16} />,
  },
  {
    id: "bitcoin",
    title: "比特币抗量子实验室",
    subtitle: "secp256k1 / UTXO / P2QRH",
    icon: <Bitcoin size={16} />,
  },
];

interface ShellSidebarProps {
  activeWorkbench: WorkbenchId;
  collapsed: boolean;
  engineLoadedCount: number;
  engineTotalCount: number;
  auditChainValid: boolean;
  onSelect: (id: WorkbenchId) => void;
  onToggleCollapse: () => void;
}

export const ShellSidebar: React.FC<ShellSidebarProps> = ({
  activeWorkbench,
  collapsed,
  engineLoadedCount,
  engineTotalCount,
  auditChainValid,
  onSelect,
  onToggleCollapse,
}) => {
  return (
    <aside className={`qs-sidebar ${collapsed ? "collapsed" : ""}`}>
      <nav className="qs-nav-list" aria-label="安全中心导航">
        {!collapsed && <div className="qs-nav-heading">安全中心</div>}
        {NAV_ITEMS.map((item) => {
          const isActive = item.id === activeWorkbench;
          return (
            <button
              key={item.id}
              type="button"
              className={`qs-nav-item ${isActive ? "active" : ""}`}
              onClick={() => onSelect(item.id)}
              title={collapsed ? `${item.title} - ${item.subtitle}` : undefined}
            >
              <span
                style={{
                  color: isActive ? "var(--accent)" : "var(--text-secondary)",
                  display: "inline-flex",
                  flexShrink: 0,
                }}
              >
                {item.icon}
              </span>
              {!collapsed && (
                <span className="qs-nav-meta">
                  <span className="qs-nav-title">{item.title}</span>
                  <span className="qs-nav-sub">{item.subtitle}</span>
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="qs-sidebar-footer">
        {!collapsed && (
          <>
            <div className="qs-sidebar-stat">
              <span>C++20 内核</span>
              <span
                className="qs-mono"
                style={{
                  color:
                    engineLoadedCount === engineTotalCount && engineTotalCount > 0
                      ? "var(--risk-safe)"
                      : "var(--risk-high)",
                  fontWeight: 600,
                }}
              >
                {engineLoadedCount}/{engineTotalCount}
              </span>
            </div>
            <div className="qs-sidebar-stat">
              <span>审计链</span>
              <span
                className="qs-mono"
                style={{
                  color: auditChainValid
                    ? "var(--risk-safe)"
                    : "var(--risk-critical)",
                  fontWeight: 600,
                }}
              >
                {auditChainValid ? "完整" : "异常"}
              </span>
            </div>
            <a
              className="qs-sidebar-link"
              href="/docs"
              target="_blank"
              rel="noreferrer"
            >
              <span>接口文档 /docs</span>
              <ExternalLink size={12} />
            </a>
          </>
        )}

        <button
          type="button"
          className="qs-btn ghost sm"
          style={{ width: "100%", justifyContent: collapsed ? "center" : "flex-start" }}
          onClick={onToggleCollapse}
          title={collapsed ? "展开侧栏" : "收起侧栏"}
        >
          {collapsed ? <PanelLeftOpen size={14} /> : <PanelLeftClose size={14} />}
          {!collapsed && <span>收起侧栏</span>}
        </button>
      </div>
    </aside>
  );
};
