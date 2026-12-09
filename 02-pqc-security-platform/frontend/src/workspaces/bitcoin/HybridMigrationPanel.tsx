import React, { useEffect, useMemo, useState } from "react";
import {
  AlertOctagon,
  CheckCircle2,
  Cpu,
  FileSignature,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { bitcoinApi } from "../../api/bitcoinClient";
import type {
  BtcAuditFinding,
  BtcDestinationType,
  BtcMigrateResponse,
  BtcStatusResponse,
  BtcTamperMode,
} from "../../types/bitcoin";
import { BlockCapacityChartSvg } from "./BlockCapacityChartSvg";
import { fmtInt, shortHex } from "./btcFormat";

/** Block #9 coinbase (Satoshi P2PK, 50 BTC) — the canonical exposed UTXO. */
const DEFAULT_TXID = "0437cd7f8525ceed2324359c2d0ba26006d92d856a9c20fa0241106ee5a597c9";

const DESTINATIONS: Array<{ id: BtcDestinationType; pqc: string; note: string }> = [
  { id: "P2QRH-ML-DSA-65", pqc: "ML-DSA-65", note: "FIPS 204 L3 · pk 1952B / sig 3309B" },
  { id: "P2QRH-ML-DSA-44", pqc: "ML-DSA-44", note: "FIPS 204 L2 · pk 1312B / sig 2420B" },
  { id: "P2QRH-SLH-DSA-128s", pqc: "SLH-DSA-128s", note: "FIPS 205 · pk 32B / sig 7856B" },
];

const TAMPER_ACTIONS: Array<{ mode: BtcTamperMode; label: string; cls: string }> = [
  { mode: "none", label: "无篡改验真", cls: "primary" },
  { mode: "classical_sig", label: "1-Bit 经典签名篡改", cls: "danger" },
  { mode: "pqc_sig", label: "1-Bit PQC 见证篡改", cls: "danger" },
  { mode: "sighash", label: "1-Bit Sighash 篡改", cls: "warn" },
];

const TAMPER_LABEL: Record<string, string> = {
  none: "无篡改",
  classical_sig: "经典签名翻转 1 bit",
  pqc_sig: "PQC 见证翻转 1 bit",
  sighash: "Sighash 翻转 1 bit",
};

interface HistoryEntry {
  at: string;
  mode: string;
  dest: string;
  ok: boolean;
  intercepted: boolean;
  error: string;
  verifyMs: number;
}

interface HybridMigrationPanelProps {
  status: BtcStatusResponse | null;
  statusBusy: boolean;
  onRefreshStatus: () => void;
  findings: BtcAuditFinding[];
  onError: (msg: string | null) => void;
  onDataMutated: () => void;
}

export const HybridMigrationPanel: React.FC<HybridMigrationPanelProps> = ({
  status,
  statusBusy,
  onRefreshStatus,
  findings,
  onError,
  onDataMutated,
}) => {
  const [txid, setTxid] = useState(DEFAULT_TXID);
  const [vout, setVout] = useState(0);
  const [amount, setAmount] = useState(50);
  const [dest, setDest] = useState<BtcDestinationType>("P2QRH-ML-DSA-65");
  const [busyMode, setBusyMode] = useState<BtcTamperMode | null>(null);
  const [result, setResult] = useState<BtcMigrateResponse | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>([]);

  const destMeta = DESTINATIONS.find((d) => d.id === dest) ?? DESTINATIONS[0];

  const run = async (mode: BtcTamperMode, silentMutate = false) => {
    setBusyMode(mode);
    onError(null);
    try {
      const res = await bitcoinApi.hybridMigrate({
        utxo_txid: txid.trim() || DEFAULT_TXID,
        vout,
        amount_btc: amount,
        destination_type: dest,
        tamper_mode: mode,
      });
      setResult(res);
      setHistory((h) =>
        [
          {
            at: new Date().toLocaleTimeString(),
            mode,
            dest,
            ok: Boolean(res.overall_verified),
            intercepted: Boolean(res.tamper_intercepted),
            error: res.error_code || "-",
            verifyMs: Number(res.weight_metrics?.verify_time_ms ?? 0),
          },
          ...h,
        ].slice(0, 8)
      );
      if (!silentMutate) onDataMutated();
    } catch (err) {
      onError(err instanceof Error ? err.message : "P2QRH 混合迁移签名请求失败");
    } finally {
      setBusyMode(null);
    }
  };

  useEffect(() => {
    void run("none", true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const steps = useMemo(() => {
    if (!result) return [];
    const sighashTampered = result.tamper_mode === "sighash";
    return [
      {
        title: "Sighash SHA256d",
        ok: !sighashTampered,
        sub: sighashTampered ? "签名所绑定摘要被翻转" : shortHex(result.sighash_sha256d_hex, 10, 6),
      },
      {
        title: result.classical_scheme || "BIP-340 Schnorr",
        ok: Boolean(result.classical_verified),
        sub: `${result.classical_sig_bytes} B · ${result.classical_verified ? "verify ✓" : "verify ✗"}`,
      },
      {
        title: result.pqc_scheme || destMeta.pqc,
        ok: Boolean(result.pqc_verified),
        sub: `${fmtInt(result.pqc_sig_bytes)} B · ${result.pqc_verified ? "verify ✓" : "verify ✗"}`,
      },
      {
        title: "SHA3-256 承诺锚点",
        ok: Boolean(result.overall_verified),
        sub: shortHex(result.commit_reveal_sha3_anchor, 10, 6),
      },
      {
        title: "双重签名总判定",
        ok: Boolean(result.overall_verified),
        sub: result.overall_verified ? "AND(经典, PQC) = 通过" : result.error_code || "拒绝",
      },
    ];
  }, [result, destMeta.pqc]);

  const wm = result?.weight_metrics;
  const kats = status?.kat_suites || [];

  return (
    <section className="qs-card">
      <div className="qs-card-head">
        <span className="qs-card-title">
          <span className="qs-btc-section-tag">3</span>
          BIP-360 / P2QRH 双重抗量子混合迁移签名、1-Bit 篡改拦截与区块容量权衡
        </span>
        <span className="qs-card-subtitle">
          POST /api/v1/bitcoin/hybrid-migrate · GET /api/v1/bitcoin/status
        </span>
      </div>

      <div className="qs-grid-side-main">
        {/* Form */}
        <div className="qs-col" style={{ gap: 10 }}>
          {findings.length > 0 && (
            <label className="qs-field">
              <span className="qs-label">从审计结果选择待迁移 UTXO</span>
              <select
                className="qs-select"
                defaultValue=""
                onChange={(e) => {
                  const f = findings[Number(e.target.value)];
                  if (f) setAmount(Number(f.btc_amount) || 0);
                }}
              >
                <option value="" disabled>
                  选择 UTXO (自动填充金额)
                </option>
                {findings.map((f, i) => (
                  <option key={`${f.address}-${i}`} value={i}>
                    {f.label} · {f.script_type} · {f.btc_amount} BTC
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="qs-field">
            <span className="qs-label">UTXO txid (32B hex)</span>
            <input
              className="qs-input qs-mono"
              value={txid}
              maxLength={64}
              onChange={(e) => setTxid(e.target.value.replace(/[^0-9a-fA-F]/g, ""))}
            />
          </label>
          <div className="qs-kpi-grid-2">
            <label className="qs-field">
              <span className="qs-label">vout</span>
              <input
                type="number"
                className="qs-input qs-mono"
                min={0}
                value={vout}
                onChange={(e) => setVout(Math.max(0, Math.floor(Number(e.target.value) || 0)))}
              />
            </label>
            <label className="qs-field">
              <span className="qs-label">金额 (BTC)</span>
              <input
                type="number"
                className="qs-input qs-mono"
                min={0}
                step={0.1}
                value={amount}
                onChange={(e) => setAmount(Math.max(0, Number(e.target.value) || 0))}
              />
            </label>
          </div>
          <label className="qs-field">
            <span className="qs-label">目标抗量子脚本 (BIP-340 Schnorr + PQC 双签)</span>
            <select
              className="qs-select qs-mono"
              value={dest}
              onChange={(e) => setDest(e.target.value as BtcDestinationType)}
            >
              {DESTINATIONS.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.id}
                </option>
              ))}
            </select>
            <span className="qs-card-subtitle">{destMeta.note}</span>
          </label>

          <div className="qs-btc-tamper-grid" style={{ gridTemplateColumns: "repeat(2, minmax(0, 1fr))" }}>
            {TAMPER_ACTIONS.map((a) => (
              <button
                key={a.mode}
                type="button"
                className={`qs-btn ${a.cls}`}
                disabled={busyMode !== null}
                onClick={() => run(a.mode)}
              >
                {a.mode === "none" ? <FileSignature size={13} /> : <AlertOctagon size={13} />}
                {busyMode === a.mode ? "C++20 签名验证中..." : a.label}
              </button>
            ))}
          </div>
        </div>

        {/* Telemetry */}
        <div className="qs-col" style={{ gap: 10 }}>
          {!result ? (
            <div className="qs-card-elevated" style={{ color: "var(--text-muted)", fontSize: 12 }}>
              点击「无篡改验真」以 C++20 BIP-340 Schnorr + {destMeta.pqc} 对 UTXO sighash 双重签名；
              再分别点击三种 1-Bit 篡改，观察原生验证器如何逐层拦截经典签名、PQC 见证与 Sighash 的单比特翻转。
            </div>
          ) : (
            <>
              <div className={`qs-banner ${result.overall_verified ? "safe" : "critical"}`}>
                {result.overall_verified ? (
                  <ShieldCheck size={17} style={{ flexShrink: 0, color: "var(--risk-safe)" }} />
                ) : (
                  <ShieldAlert size={17} style={{ flexShrink: 0, color: "var(--risk-critical)" }} />
                )}
                <div className="qs-col" style={{ gap: 3, width: "100%" }}>
                  <div className="qs-between">
                    <span style={{ fontWeight: 700, fontSize: 12.5 }}>
                      {result.message_zh ||
                        (result.overall_verified
                          ? "双重签名验证通过 · UTXO 已安全迁移至 P2QRH 抗量子金库"
                          : result.tamper_intercepted
                            ? `已拦截篡改 · ${TAMPER_LABEL[result.tamper_mode] || result.tamper_mode} → 交易被拒绝`
                            : "验证失败 · 交易被拒绝")}
                    </span>
                    <span className="qs-mono" style={{ fontSize: 11 }}>
                      HTTP {result.http_status ?? 200} · {result.migration_id}
                    </span>
                  </div>
                  {!result.overall_verified && (
                    <span className="qs-mono" style={{ fontSize: 11, color: "var(--risk-critical)" }}>
                      error_code: {result.error_code || "HYBRID_VERIFY_FAILED"} · tamper_intercepted:{" "}
                      {String(result.tamper_intercepted)}
                    </span>
                  )}
                </div>
              </div>

              <div className="qs-btc-steps">
                {steps.map((s) => (
                  <div key={s.title} className={`qs-btc-step ${s.ok ? "ok" : "fail"}`}>
                    <span className="qs-btc-step-title">
                      {s.ok ? (
                        <CheckCircle2 size={13} style={{ color: "var(--risk-safe)" }} />
                      ) : (
                        <XCircle size={13} style={{ color: "var(--risk-critical)" }} />
                      )}
                      {s.title}
                    </span>
                    <span className="qs-btc-step-sub" title={s.sub}>
                      {s.sub}
                    </span>
                  </div>
                ))}
              </div>

              {wm && (
                <div className="qs-kpi-grid-3" style={{ gridTemplateColumns: "repeat(6, minmax(0, 1fr))" }}>
                  <div className="qs-kpi inset">
                    <span className="qs-kpi-label">传统 vB</span>
                    <span className="qs-kpi-value" style={{ fontSize: 14 }}>{fmtInt(wm.legacy_vbytes)}</span>
                  </div>
                  <div className="qs-kpi inset">
                    <span className="qs-kpi-label">混合见证 WU</span>
                    <span className="qs-kpi-value" style={{ fontSize: 14 }}>{fmtInt(wm.hybrid_witness_wu)}</span>
                  </div>
                  <div className="qs-kpi inset">
                    <span className="qs-kpi-label">混合 vB</span>
                    <span className="qs-kpi-value" style={{ fontSize: 14, color: "var(--risk-high)" }}>
                      {fmtInt(wm.hybrid_vbytes)}
                    </span>
                  </div>
                  <div className="qs-kpi inset">
                    <span className="qs-kpi-label">手续费 @10 sat/vB</span>
                    <span className="qs-kpi-value" style={{ fontSize: 14 }}>{fmtInt(wm.fee_sats_at_10_sat_vb)}</span>
                  </div>
                  <div className="qs-kpi inset">
                    <span className="qs-kpi-label">签名 ms</span>
                    <span className="qs-kpi-value" style={{ fontSize: 14 }}>{Number(wm.sign_time_ms ?? 0).toFixed(2)}</span>
                  </div>
                  <div className="qs-kpi inset">
                    <span className="qs-kpi-label">验证 ms</span>
                    <span className="qs-kpi-value" style={{ fontSize: 14 }}>{Number(wm.verify_time_ms ?? 0).toFixed(2)}</span>
                  </div>
                </div>
              )}

              <pre className="qs-code-block" style={{ maxHeight: 148 }}>
{`${result.destination_address ? `p2qrh_dest_addr   ${result.destination_address}\n` : ""}sighash_sha256d   ${result.sighash_sha256d_hex}
${(result.classical_scheme || "schnorr").slice(0, 17).padEnd(17)} ${shortHex(result.classical_sig_hex, 40, 16)}
${(result.pqc_scheme || destMeta.pqc).slice(0, 17).padEnd(17)} pk=${result.pqc_pubkey_bytes}B sig=${result.pqc_sig_bytes}B ${shortHex(result.pqc_sig_preview_hex, 24, 8)}
sha3_256_anchor   ${result.commit_reveal_sha3_anchor}`}
              </pre>
            </>
          )}

          {history.length > 0 && (
            <div className="qs-table-wrap">
              <table className="qs-table">
                <thead>
                  <tr>
                    <th>时间</th>
                    <th>篡改模式</th>
                    <th>目标脚本</th>
                    <th>结果</th>
                    <th>error_code</th>
                    <th>验证 ms</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((h, i) => (
                    <tr key={`${h.at}-${i}`}>
                      <td className="qs-mono" style={{ fontSize: 11 }}>{h.at}</td>
                      <td style={{ fontSize: 11.5 }}>{TAMPER_LABEL[h.mode] || h.mode}</td>
                      <td className="qs-mono" style={{ fontSize: 11 }}>{h.dest}</td>
                      <td>
                        <span className={`qs-pill ${h.ok ? "safe" : "critical"}`}>
                          {h.ok ? "验证通过" : h.intercepted ? "已拦截" : "拒绝"}
                        </span>
                      </td>
                      <td className="qs-mono" style={{ fontSize: 11 }}>{h.error}</td>
                      <td className="qs-mono" style={{ fontSize: 11 }}>{h.verifyMs.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Capacity + KAT */}
      <div className="qs-col" style={{ gap: 8 }}>
        <div className="qs-between">
          <span className="qs-label" style={{ color: "var(--text-primary)" }}>
            SegWit vBytes 与 4 MB 区块容量对比 (ECDSA vs Schnorr vs ML-DSA-44/65 vs SLH-DSA-128s)
          </span>
          <div className="qs-row" style={{ gap: 6 }}>
            <span
              className={`qs-pill ${status?.engine_loaded ? "safe" : "high"}`}
              title={status?.engine_name}
            >
              <Cpu size={11} />
              {status
                ? status.engine_loaded
                  ? "C++20 Engine 7 · secp256k1 + P2QRH"
                  : "引擎未加载"
                : "状态未知"}
            </span>
            <span className={`qs-pill ${status?.all_passed ? "safe" : "critical"}`}>
              KAT {status?.kats_passed ?? 0}/{status?.kats_total ?? 0}
            </span>
            <button type="button" className="qs-btn sm" onClick={onRefreshStatus} disabled={statusBusy}>
              <RefreshCw size={12} />
              {statusBusy ? "自检中..." : "重新自检"}
            </button>
          </div>
        </div>

        <BlockCapacityChartSvg schemes={status?.scheme_comparison || []} highlight={destMeta.pqc} />

        {kats.length > 0 && (
          <div className="qs-row" style={{ gap: 6 }}>
            {kats.map((k) => (
              <span
                key={k.suite}
                className={`qs-pill ${k.passed ? "safe" : "critical"}`}
                title={k.detail}
              >
                {k.passed ? <CheckCircle2 size={11} /> : <XCircle size={11} />}
                {k.suite}
              </span>
            ))}
          </div>
        )}
      </div>
    </section>
  );
};
