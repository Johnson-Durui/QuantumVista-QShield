import React, { useEffect, useMemo, useRef, useState } from "react";
import { Cpu, FileCode2, Layers, Search, Server } from "lucide-react";
import { useWorkspace } from "../../store/WorkspaceContext";
import { WorkspaceId } from "../../types/cloud";

interface CommandEntry {
  id: string;
  group: "工作区" | "仿真架构模型" | "已保存线路" | "C++20 求解器";
  title: string;
  subtitle: string;
  action: () => void;
}

const WORKSPACE_LIST: Array<{ id: WorkspaceId; title: string; subtitle: string }> = [
  { id: "overview", title: "仿真架构总览", subtitle: "目标拓扑噪声模型、自定义三路 ZNE 保真度对比与近期作业" },
  { id: "studio", title: "量子线路 IDE", subtitle: "可视化线路编排、SABRE 编译、噪声 ZNE 对比与多框架互转" },
  { id: "runtime", title: "Runtime V2 与作业", subtitle: "Sampler/Estimator PUB 批处理与持久化作业台账" },
  { id: "qec", title: "FTQC 容错纠错", subtitle: "表面码/XZZX 晶格、阈值穿越、qLDPC 与玻色子相空间" },
  { id: "solvers", title: "高性能求解器", subtitle: "真实业务 CSV/JSON 数据求解与 47 个纯软件科学计算引擎" },
  { id: "cryptanalysis", title: "量子破译与比特币 FTQC", subtitle: "Shor ECDLP 2D 逆 QFT 态矢破译、Grover PoW 振幅放大与 secp256k1 600s 内存池抢跑资源估算" },
  { id: "system", title: "系统诊断与 SDK", subtitle: "26 引擎 C++20 内核矩阵、异构仿真栈与 v9.0 SDK 代码生成" },
];

export const CommandPalette: React.FC = () => {
  const {
    commandOpen,
    setCommandOpen,
    setActiveWorkspace,
    fleet,
    setActiveBackendId,
    savedCircuits,
    openInStudio,
    solverCatalog,
    jumpToSolver,
  } = useWorkspace();

  const [query, setQuery] = useState("");
  const [selectedIdx, setSelectedIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (commandOpen) {
      setQuery("");
      setSelectedIdx(0);
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [commandOpen]);

  const entries = useMemo<CommandEntry[]>(() => {
    const items: CommandEntry[] = [];
    WORKSPACE_LIST.forEach((ws) => {
      items.push({
        id: `ws-${ws.id}`,
        group: "工作区",
        title: ws.title,
        subtitle: ws.subtitle,
        action: () => setActiveWorkspace(ws.id),
      });
    });
    [
      { id: "shor", title: "运行 Shor ECDLP 私钥破译 (y² ≡ x³ + 7 mod 11)", subtitle: "POST /api/v1/cryptanalysis/ecdlp-shor · qv_shor_ecdlp_statevector" },
      { id: "grover", title: "运行 Grover 比特币 PoW 哈希前像搜索", subtitle: "POST /api/v1/cryptanalysis/grover-pow · qv_grover_pow_preimage" },
      { id: "ftqc", title: "估算 secp256k1 FTQC 资源与 600s 内存池抢跑窗口", subtitle: "POST /api/v1/cryptanalysis/ftqc-bitcoin-resources · qv_ftqc_bitcoin_resource_estimate" },
    ].forEach((c) => {
      items.push({
        id: `crypto-${c.id}`,
        group: "C++20 求解器",
        title: c.title,
        subtitle: c.subtitle,
        action: () => setActiveWorkspace("cryptanalysis"),
      });
    });
    Object.values(fleet).forEach((b) => {
      items.push({
        id: `arch-${b.backend_id}`,
        group: "仿真架构模型",
        title: `切换架构: ${b.title}`,
        subtitle: `${b.backend_id} · ${b.num_qubits}Q · F2Q ${(b.summary.avg_2q_fidelity * 100).toFixed(2)}%`,
        action: () => setActiveBackendId(b.backend_id),
      });
    });
    savedCircuits.forEach((c) => {
      items.push({
        id: `ckt-${c.id}`,
        group: "已保存线路",
        title: c.name,
        subtitle: `${c.backend_id} · ${c.tags.join(", ") || "线路项目"}`,
        action: () => openInStudio(c.qasm, c.name, c.id),
      });
    });
    solverCatalog.forEach((s) => {
      items.push({
        id: `slv-${s.mode}`,
        group: "C++20 求解器",
        title: s.title,
        subtitle: `${s.mode} · ${s.engine} · ${s.qubits_label}`,
        action: () => jumpToSolver(s.mode),
      });
    });
    return items;
  }, [fleet, savedCircuits, solverCatalog, setActiveWorkspace, setActiveBackendId, openInStudio, jumpToSolver]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return entries.slice(0, 18);
    return entries
      .filter((e) => e.title.toLowerCase().includes(q) || e.subtitle.toLowerCase().includes(q) || e.group.toLowerCase().includes(q))
      .slice(0, 24);
  }, [entries, query]);

  if (!commandOpen) return null;

  const runItem = (entry: CommandEntry) => {
    entry.action();
    setCommandOpen(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIdx((i) => Math.min(filtered.length - 1, i + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIdx((i) => Math.max(0, i - 1));
    } else if (e.key === "Enter" && filtered[selectedIdx]) {
      e.preventDefault();
      runItem(filtered[selectedIdx]);
    }
  };

  const iconForGroup = (group: CommandEntry["group"]) => {
    if (group === "工作区") return <Layers size={13} color="var(--accent-bright)" />;
    if (group === "仿真架构模型") return <Server size={13} color="var(--emerald)" />;
    if (group === "已保存线路") return <FileCode2 size={13} color="var(--amber)" />;
    return <Cpu size={13} color="var(--text-secondary)" />;
  };

  return (
    <div className="qv-modal-backdrop" onClick={() => setCommandOpen(false)}>
      <div className="qv-cmd-modal" onClick={(e) => e.stopPropagation()} onKeyDown={handleKeyDown}>
        <div className="qv-cmd-search-row">
          <Search size={15} color="var(--text-muted)" />
          <input
            ref={inputRef}
            className="qv-cmd-input"
            placeholder="跳转至工作区、仿真架构模型、已保存线路、量子破译或 47 个 C++20 求解器..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIdx(0);
            }}
          />
          <span className="qv-kbd">ESC</span>
        </div>

        <div className="qv-cmd-results">
          {filtered.length === 0 ? (
            <div style={{ padding: "22px 14px", textAlign: "center", color: "var(--text-muted)" }}>
              未找到匹配的工作区、仿真架构、线路或求解器。
            </div>
          ) : (
            filtered.map((entry, idx) => {
              const showGroup = idx === 0 || filtered[idx - 1].group !== entry.group;
              return (
                <React.Fragment key={entry.id}>
                  {showGroup && <div className="qv-cmd-group-label">{entry.group}</div>}
                  <button
                    type="button"
                    className={`qv-cmd-item ${idx === selectedIdx ? "selected" : ""}`}
                    onMouseEnter={() => setSelectedIdx(idx)}
                    onClick={() => runItem(entry)}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: 9, minWidth: 0 }}>
                      {iconForGroup(entry.group)}
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontSize: 12.5, fontWeight: 550, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                          {entry.title}
                        </div>
                        <div className="qv-mono" style={{ fontSize: 11, color: "var(--text-muted)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                          {entry.subtitle}
                        </div>
                      </div>
                    </div>
                  </button>
                </React.Fragment>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};
