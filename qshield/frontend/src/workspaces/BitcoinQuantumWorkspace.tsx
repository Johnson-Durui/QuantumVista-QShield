import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Bitcoin, Cpu, RefreshCw, ShieldAlert, ShieldCheck, Zap } from "lucide-react";
import { bitcoinApi } from "../api/bitcoinClient";
import type {
  BtcAuditFinding,
  BtcKeygenResponse,
  BtcStatusResponse,
} from "../types/bitcoin";
import { AddressExposurePanel } from "./bitcoin/AddressExposurePanel";
import { HybridMigrationPanel } from "./bitcoin/HybridMigrationPanel";
import { UtxoAuditPanel } from "./bitcoin/UtxoAuditPanel";
import { fmtBtc } from "./bitcoin/btcFormat";
import "../styles/bitcoin.css";

interface BitcoinQuantumWorkspaceProps {
  onDataMutated: () => void;
}

type SectionKey = "keygen" | "audit" | "migrate" | "status";

const ErrorBanner: React.FC<{ msg: string | null }> = ({ msg }) =>
  msg ? (
    <div className="qs-banner critical">
      <ShieldAlert size={15} style={{ flexShrink: 0, color: "var(--risk-critical)" }} />
      <span>{msg}</span>
    </div>
  ) : null;

export const BitcoinQuantumWorkspace: React.FC<BitcoinQuantumWorkspaceProps> = ({
  onDataMutated,
}) => {
  const [status, setStatus] = useState<BtcStatusResponse | null>(null);
  const [statusBusy, setStatusBusy] = useState(false);
  const [findings, setFindings] = useState<BtcAuditFinding[]>([]);
  const [keygen, setKeygen] = useState<BtcKeygenResponse | null>(null);
  const [errors, setErrors] = useState<Record<SectionKey, string | null>>({
    keygen: null,
    audit: null,
    migrate: null,
    status: null,
  });

  const setErr = useCallback(
    (k: SectionKey) => (msg: string | null) =>
      setErrors((prev) => (prev[k] === msg ? prev : { ...prev, [k]: msg })),
    []
  );
  const onKeygenError = useMemo(() => setErr("keygen"), [setErr]);
  const onAuditError = useMemo(() => setErr("audit"), [setErr]);
  const onMigrateError = useMemo(() => setErr("migrate"), [setErr]);
  const onStatusError = useMemo(() => setErr("status"), [setErr]);

  const refreshStatus = useCallback(async () => {
    setStatusBusy(true);
    try {
      const res = await bitcoinApi.getStatus();
      setStatus(res);
      onStatusError(null);
    } catch (err) {
      onStatusError(err instanceof Error ? err.message : "比特币引擎状态读取失败");
    } finally {
      setStatusBusy(false);
    }
  }, [onStatusError]);

  useEffect(() => {
    refreshStatus();
  }, [refreshStatus]);

  const handleFindings = useCallback((f: BtcAuditFinding[]) => setFindings(f), []);
  const handleKeygen = useCallback((r: BtcKeygenResponse) => setKeygen(r), []);

  const exposedBtc = findings
    .filter((f) => f.shor_exposed_now)
    .reduce((a, f) => a + Number(f.btc_amount || 0), 0);
  const totalBtc = findings.reduce((a, f) => a + Number(f.btc_amount || 0), 0);
  const exposedFormats = (keygen?.formats || []).filter((f) => f.pubkey_exposed_at_rest).length;
  const pqcSchemes = (status?.scheme_comparison || []).filter((s) => s.quantum_safe).length;

  return (
    <div className="qs-container">
      <div className="qs-page-head">
        <div>
          <h1 className="qs-page-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Bitcoin size={19} style={{ color: "var(--risk-high)" }} />
            比特币抗量子实验室
          </h1>
          <p className="qs-page-desc">
            零依赖 C++20 secp256k1 / RFC 6979 ECDSA / BIP-340 Schnorr 引擎 · 五种锁定脚本公钥暴露面 · UTXO Shor 风险审计与 600 s 内存池抢跑仿真 · BIP-360 P2QRH 混合抗量子迁移
          </p>
        </div>
        <div className="qs-row">
          <button type="button" className="qs-btn" onClick={refreshStatus} disabled={statusBusy}>
            <RefreshCw size={13} />
            {statusBusy ? "自检中..." : "刷新引擎 KAT"}
          </button>
        </div>
      </div>

      <div className="qs-kpi-strip">
        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>第 7 引擎 · secp256k1 + PQC</span>
            <Cpu size={14} style={{ color: "var(--teal)" }} />
          </div>
          <div
            className="qs-kpi-value"
            style={{ fontSize: 14.5, color: status?.engine_loaded ? "var(--risk-safe)" : "var(--risk-high)" }}
          >
            {status ? (status.engine_loaded ? "C++20 原生已加载" : "引擎未加载") : "读取中..."}
          </div>
          <div className="qs-kpi-sub" title={status?.engine_name}>
            {status?.engine_name || "bitcoin_secp256k1_pqc_engine"}
          </div>
        </div>
        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>官方向量 KAT 自检</span>
            {status?.all_passed ? (
              <ShieldCheck size={14} style={{ color: "var(--risk-safe)" }} />
            ) : (
              <ShieldAlert size={14} style={{ color: "var(--risk-high)" }} />
            )}
          </div>
          <div
            className="qs-kpi-value"
            style={{ color: status?.all_passed ? "var(--risk-safe)" : "var(--risk-high)" }}
          >
            {status?.kats_passed ?? 0}/{status?.kats_total ?? 0}
          </div>
          <div className="qs-kpi-sub">SHA-256 · RIPEMD-160 · ECDSA · BIP-340</div>
        </div>
        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>静态暴露公钥脚本</span>
            <ShieldAlert size={14} style={{ color: "var(--risk-critical)" }} />
          </div>
          <div className="qs-kpi-value" style={{ color: "var(--risk-critical)" }}>
            {keygen ? `${exposedFormats} / ${keygen.formats.length}` : "-"}
          </div>
          <div className="qs-kpi-sub">P2PK · P2TR 链上裸公钥</div>
        </div>
        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>组合中 Shor 可立即攻击</span>
            <Zap size={14} style={{ color: "var(--risk-high)" }} />
          </div>
          <div className="qs-kpi-value" style={{ color: "var(--risk-high)" }}>
            {findings.length ? fmtBtc(exposedBtc, 1) : "-"}
          </div>
          <div className="qs-kpi-sub">
            {findings.length && totalBtc > 0
              ? `占组合 ${((exposedBtc / totalBtc) * 100).toFixed(1)}%`
              : "等待 UTXO 审计"}
          </div>
        </div>
        <div className="qs-kpi">
          <div className="qs-kpi-label">
            <span>抗量子签名方案</span>
            <ShieldCheck size={14} style={{ color: "var(--accent)" }} />
          </div>
          <div className="qs-kpi-value">
            {status ? `${pqcSchemes} / ${status.scheme_comparison.length}` : "-"}
          </div>
          <div className="qs-kpi-sub">ML-DSA-44/65 · SLH-DSA-128s</div>
        </div>
      </div>

      <ErrorBanner msg={errors.status} />

      <ErrorBanner msg={errors.keygen} />
      <AddressExposurePanel onError={onKeygenError} onGenerated={handleKeygen} />

      <ErrorBanner msg={errors.audit} />
      <UtxoAuditPanel onError={onAuditError} onFindings={handleFindings} />

      <ErrorBanner msg={errors.migrate} />
      <HybridMigrationPanel
        status={status}
        statusBusy={statusBusy}
        onRefreshStatus={refreshStatus}
        findings={findings}
        onError={onMigrateError}
        onDataMutated={onDataMutated}
      />
    </div>
  );
};
