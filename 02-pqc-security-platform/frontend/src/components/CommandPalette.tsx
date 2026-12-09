import React, { useEffect, useMemo, useRef, useState } from "react";
import { Search } from "lucide-react";
import type { WorkbenchId } from "./ShellTopbar";

export interface PaletteCommand {
  id: string;
  group: string;
  title: string;
  subtitle: string;
  keywords: string;
  shortcut?: string;
  run: () => void;
}

interface CommandPaletteProps {
  open: boolean;
  commands: PaletteCommand[];
  onClose: () => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  open,
  commands,
  onClose,
}) => {
  const [query, setQuery] = useState("");
  const [selectedIdx, setSelectedIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      setSelectedIdx(0);
      window.setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter((cmd) => {
      const hay = `${cmd.title} ${cmd.subtitle} ${cmd.keywords} ${cmd.group}`.toLowerCase();
      return hay.includes(q);
    });
  }, [commands, query]);

  useEffect(() => {
    if (selectedIdx >= filtered.length) {
      setSelectedIdx(0);
    }
  }, [filtered.length, selectedIdx]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedIdx((i) => (filtered.length ? (i + 1) % filtered.length : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIdx((i) =>
          filtered.length ? (i - 1 + filtered.length) % filtered.length : 0
        );
      } else if (e.key === "Enter" && filtered[selectedIdx]) {
        e.preventDefault();
        filtered[selectedIdx].run();
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, filtered, selectedIdx, onClose]);

  if (!open) return null;

  const grouped = filtered.reduce<Record<string, PaletteCommand[]>>((acc, item) => {
    if (!acc[item.group]) acc[item.group] = [];
    acc[item.group].push(item);
    return acc;
  }, {});

  let flatIndex = 0;

  return (
    <div
      className="qs-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="命令面板"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="qs-modal" style={{ width: "min(600px, 92vw)" }}>
        <div className="qs-cmd-search-row">
          <Search size={15} style={{ color: "var(--text-muted)" }} />
          <input
            ref={inputRef}
            className="qs-cmd-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索安全工作台、CBOM 扫描、KMS 验链、混合加密、比特币 P2QRH 或内核压测..."
          />
          <span className="qs-kbd">ESC</span>
        </div>

        <div className="qs-cmd-results">
          {filtered.length === 0 ? (
            <div
              style={{
                padding: "24px 12px",
                textAlign: "center",
                color: "var(--text-muted)",
                fontSize: 12,
              }}
            >
              未找到匹配的安全操作命令
            </div>
          ) : (
            Object.entries(grouped).map(([group, items]) => (
              <div key={group}>
                <div className="qs-cmd-group-label">{group}</div>
                {items.map((cmd) => {
                  const idx = flatIndex++;
                  const isSel = idx === selectedIdx;
                  return (
                    <button
                      key={cmd.id}
                      type="button"
                      className={`qs-cmd-item ${isSel ? "selected" : ""}`}
                      onMouseEnter={() => setSelectedIdx(idx)}
                      onClick={() => {
                        cmd.run();
                        onClose();
                      }}
                    >
                      <span className="qs-col" style={{ gap: 1 }}>
                        <span style={{ fontWeight: 550, fontSize: 12.5 }}>
                          {cmd.title}
                        </span>
                        <span style={{ fontSize: 11, color: "var(--text-muted)" }}>
                          {cmd.subtitle}
                        </span>
                      </span>
                      {cmd.shortcut && (
                        <span className="qs-kbd">{cmd.shortcut}</span>
                      )}
                    </button>
                  );
                })}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};

export function createNavigationCommands(
  onNavigate: (id: WorkbenchId) => void,
  onToggleTheme: () => void,
  onRefresh: () => void
): PaletteCommand[] {
  return [
    {
      id: "nav-overview",
      group: "工作台跳转",
      title: "安全态势与合规总览",
      subtitle: "查看抗量子就绪度评分、算法分布与 Mosca HNDL 风险",
      keywords: "overview compliance mosca hndl risk posture",
      shortcut: "G 1",
      run: () => onNavigate("overview"),
    },
    {
      id: "nav-scanner",
      group: "工作台跳转",
      title: "CBOM 资产扫描与代码迁移",
      subtitle: "扫描工程代码库、Nginx/TLS 配置或 PEM 证书并导出 CycloneDX 1.6",
      keywords: "cbom scan scanner cyclonedx rsa nginx pem diff",
      shortcut: "G 2",
      run: () => onNavigate("scanner"),
    },
    {
      id: "nav-kms",
      group: "工作台跳转",
      title: "PQC 密钥托管中心 (KMS)",
      subtitle: "管理 ML-KEM / ML-DSA / SLH-DSA 密钥轮换、吊销与 SHA-256 审计链",
      keywords: "kms key rotate revoke audit hash chain",
      shortcut: "G 3",
      run: () => onNavigate("kms"),
    },
    {
      id: "nav-gateway",
      group: "工作台跳转",
      title: "混合加解密与签名网关",
      subtitle: "执行 X25519+ML-KEM-768 信封加密、ML-DSA 签章与 TLS 1.3 握手分析",
      keywords: "gateway hybrid envelope aes gcm mldsa slhdsa tls handshake tamper",
      shortcut: "G 4",
      run: () => onNavigate("gateway"),
    },
    {
      id: "nav-pki",
      group: "工作台跳转",
      title: "PQC PKI 证书中心",
      subtitle: "检视三级抗量子证书信任链、签发服务证书与 CRL 吊销验证",
      keywords: "pki cert ca root intermediate leaf crl revoke",
      shortcut: "G 5",
      run: () => onNavigate("pki"),
    },
    {
      id: "nav-diagnostics",
      group: "工作台跳转",
      title: "C++20 密码内核、威胁估算与 SDK",
      subtitle: "7/7 AVX2+OpenMP 引擎自检、实时压测、Shor/Grover 估算与 SDK",
      keywords: "cpp20 kernel doctor bench shor grover sdk cli curl python",
      shortcut: "G 6",
      run: () => onNavigate("diagnostics"),
    },
    {
      id: "nav-bitcoin",
      group: "工作台跳转",
      title: "比特币抗量子实验室",
      subtitle: "secp256k1 全格式地址公钥暴露面、UTXO 量子风险审计、内存池抢跑仿真与 BIP-360 P2QRH 混合迁移",
      keywords: "bitcoin btc secp256k1 p2pk p2pkh p2wpkh p2tr taproot p2qrh bip360 bip340 schnorr utxo mempool rbf shor ecdlp mldsa slhdsa",
      shortcut: "G 7",
      run: () => onNavigate("bitcoin"),
    },
    {
      id: "act-theme",
      group: "快捷控制",
      title: "切换深色 / 浅色安全主题",
      subtitle: "在 Obsidian Vault Dark 与 Audit Paper Light 间切换",
      keywords: "theme dark light",
      run: onToggleTheme,
    },
    {
      id: "act-refresh",
      group: "快捷控制",
      title: "刷新全局安全态势与引擎遥测",
      subtitle: "重新拉取总览、KMS 审计链及 7/7 C++20 内核状态",
      keywords: "refresh reload sync",
      run: onRefresh,
    },
  ];
}
