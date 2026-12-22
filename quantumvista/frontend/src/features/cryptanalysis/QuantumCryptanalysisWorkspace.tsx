import React, { useCallback, useState } from "react";
import { Bitcoin, Hash, KeyRound, ServerCog, ShieldCheck } from "lucide-react";
import type { EcdlpShorResponse, FtqcBitcoinResponse, GroverPowResponse, ResultSource } from "../../types/cloud";
import { KpiCard, StatusPill } from "../../components/ui/Primitives";
import { EcdlpShorPanel } from "./EcdlpShorPanel";
import { GroverPowPanel } from "./GroverPowPanel";
import { FtqcBitcoinPanel } from "./FtqcBitcoinPanel";
import { fmtProb, fmtSeconds } from "./CryptanalysisCharts";

type PanelId = "shor" | "grover" | "ftqc";

const PANELS: Array<{ id: PanelId; label: string; icon: React.ReactNode }> = [
  { id: "shor", label: "A · Shor ECDLP 态矢破译", icon: <KeyRound size={13} /> },
  { id: "grover", label: "B · Grover PoW 振幅放大", icon: <Hash size={13} /> },
  { id: "ftqc", label: "C · secp256k1 FTQC 资源与 600s 窗口", icon: <ServerCog size={13} /> },
];

export const QuantumCryptanalysisWorkspace: React.FC = () => {
  const [panel, setPanel] = useState<PanelId>(() => {
    try {
      const q = new URLSearchParams(window.location.search).get("panel");
      return q === "grover" || q === "ftqc" || q === "shor" ? q : "shor";
    } catch {
      return "shor";
    }
  });
  const [shor, setShor] = useState<EcdlpShorResponse | null>(null);
  const [grover, setGrover] = useState<GroverPowResponse | null>(null);
  const [ftqc, setFtqc] = useState<FtqcBitcoinResponse | null>(null);
  const [sources, setSources] = useState<Record<PanelId, ResultSource | null>>({ shor: null, grover: null, ftqc: null });

  const onShor = useCallback((d: EcdlpShorResponse, s: ResultSource) => {
    setShor(d);
    setSources((prev) => ({ ...prev, shor: s }));
  }, []);
  const onGrover = useCallback((d: GroverPowResponse, s: ResultSource) => {
    setGrover(d);
    setSources((prev) => ({ ...prev, grover: s }));
  }, []);
  const onFtqc = useCallback((d: FtqcBitcoinResponse, s: ResultSource) => {
    setFtqc(d);
    setSources((prev) => ({ ...prev, ftqc: s }));
  }, []);

  const fastest = ftqc?.architectures.length
    ? ftqc.architectures.reduce((best, a) => (a.break_time_sec < best.break_time_sec ? a : best), ftqc.architectures[0])
    : null;
  const mempoolBreakers = ftqc?.architectures.filter((a) => a.breaks_mempool_600s).length ?? 0;
  const liveCount = Object.values(sources).filter((s) => s === "live").length;
  const anySource = Object.values(sources).some((s) => s !== null);

  return (
    <div className="qv-container">
      <div className="qv-page-head">
        <div>
          <h1 className="qv-page-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Bitcoin size={18} color="var(--amber)" />
            量子破译与比特币 FTQC 威胁评估
          </h1>
          <p className="qv-page-desc">
            第 26 号 C++20 引擎 <code className="qv-mono">shor_ecdlp_grover_engine</code>：玩具素数域 secp256k1 同族曲线上的精确 Shor ECDLP 态矢仿真、Grover PoW 前像振幅放大与 256-bit 容错量子资源估算。仅用于防御性迁移评估与教学，不具备攻击真实密钥的能力。
          </p>
        </div>
        <div className="qv-row" style={{ gap: 6 }}>
          <StatusPill label="qv_shor_ecdlp_statevector" tone="blue" />
          <StatusPill label="qv_grover_pow_preimage" tone="blue" />
          <StatusPill label="qv_ftqc_bitcoin_resource_estimate" tone="blue" />
        </div>
      </div>

      <div className="qv-kpi-strip">
        <KpiCard
          label="Shor 私钥恢复"
          value={shor ? (shor.verified ? `d̂ = ${shor.recovered_d} ✓` : `d̂ = ${shor.recovered_d ?? "—"} ✗`) : "—"}
          sub={shor ? `r = ${shor.curve.subgroup_order_r} · P_succ ${fmtProb(shor.success_probability, 1)}` : "等待态矢演化"}
          tone={shor ? (shor.verified ? "emerald" : "rose") : "default"}
        />
        <KpiCard
          label="Grover 二次加速"
          value={grover ? `×${grover.quadratic_speedup_factor.toFixed(2)}` : "—"}
          sub={grover ? `k* = ${grover.optimal_iterations} · 峰值 ${fmtProb(grover.quantum_peak_prob, 1)}` : "等待振幅放大"}
          tone="blue"
        />
        <KpiCard
          label="最快 secp256k1 破解"
          value={fastest ? fmtSeconds(fastest.break_time_sec) : "—"}
          sub={fastest ? fastest.arch_name : "等待 FTQC 估算"}
          tone={fastest ? (fastest.breaks_mempool_600s ? "rose" : "amber") : "default"}
        />
        <KpiCard
          label="600s 内存池可抢跑架构"
          value={ftqc ? `${mempoolBreakers} / ${ftqc.architectures.length}` : "—"}
          sub={ftqc ? `拥堵 ${ftqc.congestion_window_sec}s 内: ${ftqc.architectures.filter((a) => a.breaks_congestion_3600s).length} 种` : "比特币 10 分钟出块窗口"}
          tone={mempoolBreakers > 0 ? "rose" : "emerald"}
        />
        <KpiCard
          label="计算数据源"
          value={!anySource ? "连接中" : liveCount === 3 ? "C++20 实时" : liveCount > 0 ? `${liveCount}/3 实时` : "浏览器回退"}
          sub={liveCount === 3 ? "/api/v1/cryptanalysis/* 网关在线" : "离线精确仿真 / 解析模型"}
          tone={liveCount === 3 ? "emerald" : "amber"}
        />
      </div>

      <div className="qv-row" style={{ justifyContent: "space-between" }}>
        <div className="qv-tabs" role="tablist" aria-label="密码分析面板切换">
          {PANELS.map((pn) => (
            <button key={pn.id} type="button" role="tab" aria-selected={panel === pn.id} className={`qv-tab ${panel === pn.id ? "active" : ""}`} onClick={() => setPanel(pn.id)}>
              {pn.icon}
              <span>{pn.label}</span>
            </button>
          ))}
        </div>
        <span className="qv-row" style={{ gap: 6, fontSize: 11.5, color: "var(--text-muted)" }}>
          <ShieldCheck size={13} color="var(--emerald)" />
          防御性研究：迁移至 BIP-360 / P2QRH 与 ML-DSA / SLH-DSA 混合签名
        </span>
      </div>

      <div hidden={panel !== "shor"}>
        <EcdlpShorPanel onResult={onShor} />
      </div>
      <div hidden={panel !== "grover"}>
        <GroverPowPanel onResult={onGrover} />
      </div>
      <div hidden={panel !== "ftqc"}>
        <FtqcBitcoinPanel onResult={onFtqc} />
      </div>
    </div>
  );
};
