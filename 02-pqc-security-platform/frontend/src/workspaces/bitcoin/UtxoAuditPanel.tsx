import React, { useEffect, useMemo, useState } from "react";
import { Activity, Gauge, ShieldAlert, ShieldCheck, Timer, Wallet } from "lucide-react";
import { bitcoinApi } from "../../api/bitcoinClient";
import { riskColor, riskLabelZh, riskPillClass } from "../../components/VisualCharts";
import type { BtcAuditFinding, BtcAuditResponse } from "../../types/bitcoin";
import { fmtBtc, fmtPct, fmtSec, shortHex } from "./btcFormat";
import { MempoolSnipeCurveSvg } from "./MempoolSnipeCurveSvg";

const SLIDER_MIN = 30;
const SLIDER_MAX = 86400;
const CONGESTED_MULTIPLIER = 6.0;

function posToSec(pos: number): number {
  const raw = SLIDER_MIN * (SLIDER_MAX / SLIDER_MIN) ** (pos / 1000);
  if (raw < 600) return Math.round(raw / 10) * 10;
  if (raw < 3600) return Math.round(raw / 30) * 30;
  return Math.round(raw / 300) * 300;
}
function secToPos(sec: number): number {
  return Math.round((Math.log(sec / SLIDER_MIN) / Math.log(SLIDER_MAX / SLIDER_MIN)) * 1000);
}

const EXPOSURE_CLASS_ZH: Record<string, string> = {
  AT_REST_PUBKEY_EXPOSED: "静态公钥裸露 (At-Rest)",
  MEMPOOL_EXPOSURE_ON_SPEND: "花费时内存池暴露 (Mempool)",
  QUANTUM_SAFE: "抗量子金库 (P2QRH)",
};

const PRESETS: Array<{ sec: number; label: string }> = [
  { sec: 60, label: "1 min 激进" },
  { sec: 420, label: "7 min 基线" },
  { sec: 1800, label: "30 min" },
  { sec: 86400, label: "1 天 (Webber 2022)" },
];

interface UtxoAuditPanelProps {
  onError: (msg: string | null) => void;
  onFindings?: (findings: BtcAuditFinding[]) => void;
}

export const UtxoAuditPanel: React.FC<UtxoAuditPanelProps> = ({ onError, onFindings }) => {
  const [shorSec, setShorSec] = useState(420);
  const [congested, setCongested] = useState(false);
  const [audit, setAudit] = useState<BtcAuditResponse | null>(null);
  const [busy, setBusy] = useState(false);

  const multiplier = congested ? CONGESTED_MULTIPLIER : 1.0;

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(async () => {
      setBusy(true);
      try {
        const res = await bitcoinApi.auditUtxos({
          utxos: null,
          qpu_shor_time_sec: shorSec,
          mempool_congestion_multiplier: multiplier,
        });
        if (!active) return;
        setAudit(res);
        onFindings?.(res.findings || []);
        onError(null);
      } catch (err) {
        if (active) onError(err instanceof Error ? err.message : "UTXO 量子风险审计失败");
      } finally {
        if (active) setBusy(false);
      }
    }, 200);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [shorSec, multiplier, onError, onFindings]);

  const s = audit?.summary;
  const total = Math.max(1e-9, s?.total_btc ?? 0);
  const stack = useMemo(() => {
    if (!s) return [];
    const parts = [
      { k: "at", v: s.at_rest_vulnerable_btc, c: "var(--risk-critical)", t: "静态公钥暴露 (立即可被 Shor)" },
      { k: "mp", v: s.mempool_snipe_vulnerable_btc, c: "var(--risk-high)", t: "仅花费时内存池可被抢跑" },
      { k: "safe", v: s.quantum_safe_btc, c: "var(--risk-safe)", t: "抗量子 (P2QRH)" },
    ];
    const sum = parts.reduce((a, p) => a + Math.max(0, p.v), 0);
    const denom = Math.max(total, sum);
    return parts.map((p) => ({ ...p, pct: (Math.max(0, p.v) / denom) * 100 }));
  }, [s, total]);

  const findings = audit?.findings || [];

  return (
    <section className="qs-card">
      <div className="qs-card-head">
        <span className="qs-card-title">
          <span className="qs-btc-section-tag">2</span>
          UTXO 资产组合量子风险审计与 10 分钟内存池抢跑仿真 (Mempool RBF Sniping)
        </span>
        <span className="qs-card-subtitle">
          POST /api/v1/bitcoin/audit-utxos · 6 UTXO 预置组合 · 泊松出块模型
        </span>
      </div>

      {/* Controls */}
      <div className="qs-grid-2">
        <div className="qs-card-elevated qs-col" style={{ gap: 8 }}>
          <div className="qs-between">
            <span className="qs-label" style={{ color: "var(--text-primary)" }}>
              <Timer size={12} style={{ verticalAlign: -2, marginRight: 4 }} />
              CRQC 量子处理器 Shor ECDLP 单密钥破解耗时
            </span>
            <span
              className="qs-mono"
              style={{
                fontWeight: 700,
                fontSize: 14,
                color: shorSec < 600 ? "var(--risk-critical)" : "var(--risk-high)",
              }}
            >
              {fmtSec(shorSec)}
            </span>
          </div>
          <input
            type="range"
            className="qs-range"
            min={0}
            max={1000}
            value={secToPos(shorSec)}
            onChange={(e) => setShorSec(posToSec(Number(e.target.value)))}
            aria-label="Shor 运行时间"
          />
          <div className="qs-row" style={{ gap: 6 }}>
            {PRESETS.map((p) => (
              <button
                key={p.sec}
                type="button"
                className={`qs-btn sm ${shorSec === p.sec ? "primary" : ""}`}
                onClick={() => setShorSec(p.sec)}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        <div className="qs-card-elevated qs-col" style={{ gap: 8 }}>
          <div className="qs-between">
            <span className="qs-label" style={{ color: "var(--text-primary)" }}>
              <Activity size={12} style={{ verticalAlign: -2, marginRight: 4 }} />
              内存池拥堵状态 (确认等待窗口倍数)
            </span>
            <span className="qs-mono" style={{ fontWeight: 700 }}>
              ×{multiplier.toFixed(1)} · τ = {fmtSec(600 * multiplier)}
            </span>
          </div>
          <div className="qs-tabs" style={{ width: "100%" }}>
            <button
              type="button"
              className={`qs-tab ${!congested ? "active" : ""}`}
              style={{ flex: 1, justifyContent: "center" }}
              onClick={() => setCongested(false)}
            >
              正常出块 (normal)
            </button>
            <button
              type="button"
              className={`qs-tab ${congested ? "active" : ""}`}
              style={{ flex: 1, justifyContent: "center" }}
              onClick={() => setCongested(true)}
            >
              拥堵 / 低费率卡单 (congested)
            </button>
          </div>
          <span className="qs-card-subtitle">
            花费交易广播后公钥即暴露于内存池；若 Shor 在确认前完成，攻击者可用更高费率 RBF 替换并劫持资金。
          </span>
        </div>
      </div>

      {/* KPI */}
      <div className="qs-kpi-grid-4" style={{ gridTemplateColumns: "repeat(6, minmax(0, 1fr))" }}>
        <div className="qs-kpi inset">
          <span className="qs-kpi-label">
            组合总额 <Wallet size={13} style={{ color: "var(--accent)" }} />
          </span>
          <span className="qs-kpi-value">{fmtBtc(s?.total_btc, 1)}</span>
          <span className="qs-kpi-sub">{findings.length} 个 UTXO</span>
        </div>
        <div className="qs-kpi inset">
          <span className="qs-kpi-label">
            静态暴露 <ShieldAlert size={13} style={{ color: "var(--risk-critical)" }} />
          </span>
          <span className="qs-kpi-value" style={{ color: "var(--risk-critical)" }}>
            {fmtBtc(s?.at_rest_vulnerable_btc, 1)}
          </span>
          <span className="qs-kpi-sub">P2PK / P2TR / 地址复用</span>
        </div>
        <div className="qs-kpi inset">
          <span className="qs-kpi-label">
            内存池可抢跑 <Timer size={13} style={{ color: "var(--risk-high)" }} />
          </span>
          <span className="qs-kpi-value" style={{ color: "var(--risk-high)" }}>
            {fmtBtc(s?.mempool_snipe_vulnerable_btc, 1)}
          </span>
          <span className="qs-kpi-sub">花费时窗口暴露</span>
        </div>
        <div className="qs-kpi inset">
          <span className="qs-kpi-label">
            抗量子安全 <ShieldCheck size={13} style={{ color: "var(--risk-safe)" }} />
          </span>
          <span className="qs-kpi-value" style={{ color: "var(--risk-safe)" }}>
            {fmtBtc(s?.quantum_safe_btc, 1)}
          </span>
          <span className="qs-kpi-sub">BIP-360 P2QRH 金库</span>
        </div>
        <div className="qs-kpi inset">
          <span className="qs-kpi-label">
            组合风险评分 <Gauge size={13} style={{ color: "var(--teal)" }} />
          </span>
          <span
            className="qs-kpi-value"
            style={{ color: riskColor((s?.portfolio_risk_score ?? 0) >= 70 ? "CRITICAL" : (s?.portfolio_risk_score ?? 0) >= 40 ? "HIGH" : "SAFE") }}
          >
            {(s?.portfolio_risk_score ?? 0).toFixed(1)}
            <span style={{ fontSize: 11, color: "var(--text-muted)" }}> / 100</span>
          </span>
          <span className="qs-kpi-sub">{busy ? "重新审计中..." : "资金加权"}</span>
        </div>
        <div className="qs-kpi inset">
          <span className="qs-kpi-label">花费抢跑概率</span>
          <span
            className="qs-kpi-value"
            style={{ color: (s?.mempool_snipe_probability ?? 0) > 0.5 ? "var(--risk-critical)" : "var(--risk-high)" }}
          >
            {fmtPct(s?.mempool_snipe_probability)}
          </span>
          <span className="qs-kpi-sub">t = {fmtSec(shorSec)} · ×{multiplier.toFixed(1)}</span>
        </div>
      </div>

      {/* Stacked breakdown */}
      {s && (
        <div className="qs-col" style={{ gap: 6 }}>
          <div className="qs-btc-stack" role="img" aria-label="BTC 量子暴露占比">
            {stack.map((p) => (
              <span key={p.k} title={`${p.t}: ${fmtBtc(p.v)}`} style={{ width: `${p.pct}%`, background: p.c }} />
            ))}
          </div>
          <div className="qs-row" style={{ gap: 14, fontSize: 11 }}>
            {stack.map((p) => (
              <span key={p.k} className="qs-row" style={{ gap: 5 }}>
                <span style={{ width: 8, height: 8, borderRadius: 2, background: p.c }} />
                <span style={{ color: "var(--text-secondary)" }}>{p.t}</span>
                <span className="qs-mono">{p.pct.toFixed(1)}%</span>
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="qs-grid-main-side">
        <div className="qs-col" style={{ gap: 6 }}>
          <span className="qs-label" style={{ color: "var(--text-primary)" }}>
            泊松内存池抢跑成功概率曲线 (normal vs congested vs 600s 阈值)
          </span>
          <MempoolSnipeCurveSvg
            curve={audit?.mempool_race_curve || []}
            shorSec={shorSec}
            congestionMultiplier={CONGESTED_MULTIPLIER}
            congested={congested}
          />
        </div>

        <div className="qs-col" style={{ gap: 6 }}>
          <span className="qs-label" style={{ color: "var(--text-primary)" }}>
            暴露等级解读
          </span>
          <div className="qs-card-elevated qs-col" style={{ gap: 7, fontSize: 11.5 }}>
            <span>
              <b style={{ color: "var(--risk-critical)" }}>Tier 1 静态暴露：</b>
              P2PK 中本聪币与 P2TR Taproot 输出把 secp256k1 公钥 (或 x-only 调整公钥) 直接写在链上，CRQC 可离线执行 Shor ECDLP，无需等待任何花费。
            </span>
            <span>
              <b style={{ color: "var(--risk-critical)" }}>Tier 2 地址复用：</b>
              1... / bc1q... 地址一旦花费过，公钥已出现在历史见证中，剩余余额等同静态暴露。
            </span>
            <span>
              <b style={{ color: "var(--risk-high)" }}>Tier 3 花费窗口：</b>
              全新 HASH160 冷钱包静态安全 (Grover 仅 2^80)，但花费广播后公钥进入内存池，需在约 600 s 内确认。
            </span>
            <span>
              <b style={{ color: "var(--risk-safe)" }}>Tier 4 抗量子：</b>
              BIP-360 P2QRH 以 SHA3-256 承诺 + ML-DSA / SLH-DSA 见证锁定，Shor 无可攻击的离散对数结构。
            </span>
          </div>
        </div>
      </div>

      {/* Findings */}
      <div className="qs-table-wrap">
        <table className="qs-table">
          <thead>
            <tr>
              <th>UTXO</th>
              <th>脚本类型</th>
              <th>地址</th>
              <th style={{ textAlign: "right" }}>金额</th>
              <th>暴露类别</th>
              <th>Shor 当前可攻击</th>
              <th>花费抢跑概率</th>
              <th>风险</th>
              <th>迁移动作</th>
            </tr>
          </thead>
          <tbody>
            {findings.length === 0 ? (
              <tr>
                <td colSpan={9} style={{ textAlign: "center", color: "var(--text-muted)" }}>
                  {busy ? "正在调用 UTXO 暴露面审计..." : "暂无审计结果"}
                </td>
              </tr>
            ) : (
              findings.map((f, i) => (
                <tr key={`${f.address}-${i}`}>
                  <td style={{ fontWeight: 600, maxWidth: 210 }}>{f.label}</td>
                  <td className="qs-mono">{f.script_type}</td>
                  <td className="qs-mono" style={{ fontSize: 11 }} title={f.address}>
                    {shortHex(f.address, 10, 6)}
                  </td>
                  <td className="qs-mono" style={{ textAlign: "right", fontWeight: 600 }}>
                    {fmtBtc(f.btc_amount, 2)}
                  </td>
                  <td style={{ fontSize: 11.5 }} title={f.exposure_class}>
                    {EXPOSURE_CLASS_ZH[f.exposure_class] || f.exposure_class}
                  </td>
                  <td>
                    <span className={`qs-pill ${f.shor_exposed_now ? "critical" : "safe"}`}>
                      {f.shor_exposed_now ? "是 · 公钥已暴露" : "否"}
                    </span>
                  </td>
                  <td style={{ minWidth: 120 }}>
                    <div className="qs-col" style={{ gap: 3 }}>
                      <span className="qs-mono" style={{ fontSize: 11 }}>
                        {fmtPct(f.snipe_prob_on_spend)}
                      </span>
                      <div className="qs-progress-track" style={{ height: 5 }}>
                        <div
                          className="qs-progress-fill"
                          style={{
                            width: `${Math.min(100, Math.max(0, f.snipe_prob_on_spend * 100))}%`,
                            background: riskColor(f.risk_level),
                          }}
                        />
                      </div>
                    </div>
                  </td>
                  <td>
                    <span className={`qs-pill ${riskPillClass(f.risk_level)}`}>
                      {riskLabelZh(f.risk_level)}
                    </span>
                  </td>
                  <td style={{ fontSize: 11.5, color: "var(--text-secondary)", maxWidth: 260 }}>
                    {f.migration_action}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
};
