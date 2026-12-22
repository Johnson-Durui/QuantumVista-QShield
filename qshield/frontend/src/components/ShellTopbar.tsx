import React from "react";
import { Command, Moon, Sun } from "lucide-react";

export type WorkbenchId =
  | "overview"
  | "scanner"
  | "kms"
  | "gateway"
  | "pki"
  | "diagnostics"
  | "bitcoin";

export const WORKBENCH_TITLES: Record<WorkbenchId, string> = {
  overview: "安全态势与合规总览",
  scanner: "CBOM 资产扫描与代码迁移",
  kms: "PQC 密钥托管中心",
  gateway: "混合加解密与签名网关",
  pki: "PQC PKI 证书中心",
  diagnostics: "C++20 密码内核与 SDK",
  bitcoin: "比特币抗量子实验室",
};

interface ShellTopbarProps {
  activeWorkbench: WorkbenchId;
  theme: "dark" | "light";
  wsConnected: boolean;
  onSelectOverview: () => void;
  onToggleTheme: () => void;
  onOpenCommandPalette: () => void;
}

export const ShellTopbar: React.FC<ShellTopbarProps> = ({
  activeWorkbench,
  theme,
  wsConnected,
  onSelectOverview,
  onToggleTheme,
  onOpenCommandPalette,
}) => {
  return (
    <header className="qs-topbar">
      <div className="qs-topbar-left">
        <button
          type="button"
          className="qs-brand-btn"
          onClick={onSelectOverview}
          title="返回安全态势总览"
        >
          <svg
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M12 2.2L20 5.6V11.8C20 16.7 16.6 20.6 12 22C7.4 20.6 4 16.7 4 11.8V5.6L12 2.2Z"
              stroke="var(--accent)"
              strokeWidth="1.8"
              fill="var(--accent-soft)"
            />
            <path
              d="M12 6.2L16.2 8.1V11.8C16.2 14.5 14.4 16.7 12 17.6C9.6 16.7 7.8 14.5 7.8 11.8V8.1L12 6.2Z"
              stroke="var(--teal)"
              strokeWidth="1.35"
            />
            <circle cx="12" cy="11.8" r="1.9" fill="var(--accent)" />
          </svg>
          <span className="qs-brand-name">量盾 QShield PQC</span>
          <span className="qs-version-badge">v2.0</span>
        </button>

        <span className="qs-breadcrumb-sep">/</span>
        <span className="qs-breadcrumb-label">
          {WORKBENCH_TITLES[activeWorkbench]}
        </span>
      </div>

      <div className="qs-topbar-right">
        <button
          type="button"
          className="qs-cmd-trigger"
          onClick={onOpenCommandPalette}
        >
          <Command size={13} />
          <span>命令面板</span>
          <span className="qs-kbd">Ctrl+K</span>
        </button>

        <div
          className="qs-status-chip"
          title={
            wsConnected
              ? "WebSocket /ws/events 实时安全审计流已连接"
              : "正在重连 WebSocket 安全审计流"
          }
        >
          <span className={`qs-dot ${wsConnected ? "online" : "warn"}`} />
          <span>{wsConnected ? "审计流在线" : "审计流重连中"}</span>
        </div>

        <button
          type="button"
          className="qs-theme-btn"
          onClick={onToggleTheme}
          title="切换深色与浅色主题"
        >
          {theme === "dark" ? <Sun size={14} /> : <Moon size={14} />}
          <span>{theme === "dark" ? "浅色主题" : "深色主题"}</span>
        </button>
      </div>
    </header>
  );
};
