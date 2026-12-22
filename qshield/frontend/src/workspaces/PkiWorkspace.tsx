import React, { useCallback, useEffect, useState } from "react";
import {
  Award,
  Ban,
  CheckCircle2,
  Plus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { qshieldApi } from "../api/client";
import { CopyCodeBlock } from "../components/DiffCodeBlock";
import type { PkiCertItem, PkiVerifyChainResponse } from "../types/qshield";
import { PkiTreeSvg } from "./PkiTreeSvg";

interface PkiWorkspaceProps {
  onDataMutated: () => void;
}

function isCertValid(status?: string): boolean {
  const s = (status || "").toUpperCase();
  return s === "VALID" || s === "ACTIVE";
}

export const PkiWorkspace: React.FC<PkiWorkspaceProps> = ({ onDataMutated }) => {
  const [certs, setCerts] = useState<PkiCertItem[]>([]);
  const [crlCount, setCrlCount] = useState(0);
  const [selectedCert, setSelectedCert] = useState<PkiCertItem | null>(null);
  const [verifyRes, setVerifyRes] = useState<PkiVerifyChainResponse | null>(
    null
  );

  // Issue form state
  const [cn, setCn] = useState("payments-v2.qshield.internal");
  const [org, setOrg] = useState("QShield Zero-Trust Core");
  const [sansText, setSansText] = useState(
    "payments-v2.qshield.internal, api-pay.qshield.internal"
  );
  const [keyAlg, setKeyAlg] = useState("ML-DSA-65");
  const [validityDays, setValidityDays] = useState(365);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadCerts = useCallback(async (preferredId?: string) => {
    setError(null);
    try {
      const res = await qshieldApi.listPkiCerts();
      const list = res.items || [];
      setCerts(list);
      setCrlCount(res.crl_count ?? 0);
      setSelectedCert((prev) => {
        const targetId = preferredId || prev?.cert_id;
        if (targetId) {
          const hit = list.find((c) => c.cert_id === targetId);
          if (hit) return hit;
        }
        return (
          list.find((c) => c.tier.toUpperCase().includes("LEAF")) ||
          list[0] ||
          null
        );
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载 PKI 证书链失败");
    }
  }, []);

  useEffect(() => {
    loadCerts();
  }, [loadCerts]);

  const handleIssue = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cn.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const inter = certs.find(
        (c) =>
          c.tier.toUpperCase().includes("INTER") &&
          isCertValid(c.status)
      );
      const issued = await qshieldApi.issuePkiCert({
        common_name: cn.trim(),
        organization: org.trim() || undefined,
        sans: sansText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        key_algorithm: keyAlg,
        issuer_cert_id: inter?.cert_id,
        validity_days: validityDays,
      });
      await loadCerts(issued.cert_id);
      const verified = await qshieldApi.verifyPkiChain(issued.cert_id);
      setVerifyRes(verified);
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "签发服务证书失败");
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyChain = async (certId: string) => {
    setBusy(true);
    setError(null);
    try {
      const res = await qshieldApi.verifyPkiChain(certId);
      setVerifyRes(res);
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "全链密码学验签失败");
    } finally {
      setBusy(false);
    }
  };

  const handleRevoke = async (certId: string) => {
    setBusy(true);
    setError(null);
    try {
      await qshieldApi.revokePkiCert(certId, "安全控制台触发 CRL 吊销实测");
      await loadCerts(certId);
      const recheck = await qshieldApi.verifyPkiChain(certId);
      setVerifyRes(recheck);
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "证书吊销失败");
    } finally {
      setBusy(false);
    }
  };

  const isSelectedActive = isCertValid(selectedCert?.status);
  const isSelectedRoot =
    selectedCert?.tier.toUpperCase().includes("ROOT") ?? false;

  return (
    <div className="qs-container">
      <div className="qs-page-head">
        <div>
          <h1 className="qs-page-title">PQC PKI 证书中心</h1>
          <p className="qs-page-desc">
            三级抗量子信任链签发 (Root CA / Intermediate CA / Leaf Service Cert)、TBS 真实密码学验签与 CRL 吊销拦截
          </p>
        </div>
        <div className="qs-row">
          <span className="qs-pill medium">证书总数 {certs.length}</span>
          <span className={`qs-pill ${crlCount > 0 ? "high" : "safe"}`}>
            CRL 已吊销 {crlCount}
          </span>
          <button
            type="button"
            className="qs-btn"
            onClick={() => loadCerts()}
            disabled={busy}
          >
            <RefreshCw size={13} />
            刷新证书库
          </button>
        </div>
      </div>

      {error && (
        <div className="qs-banner critical">
          <ShieldAlert size={15} style={{ flexShrink: 0 }} />
          <span>{error}</span>
        </div>
      )}

      {/* Interactive Trust Chain Topology + Certificate Inspector */}
      <div className="qs-grid-main-side">
        <section className="qs-card">
          <div className="qs-card-head">
            <span className="qs-card-title">
              <Award size={15} style={{ color: "var(--accent)" }} />
              三级抗量子信任链拓扑图（点击节点检视详情）
            </span>
            <span className="qs-card-subtitle">
              Root [SLH-DSA / ML-DSA-87] / Intermediate [ML-DSA-65] / Leaf [ML-DSA-44/65]
            </span>
          </div>

          <PkiTreeSvg
            certs={certs}
            selectedCertId={selectedCert?.cert_id ?? null}
            onSelect={(c) => {
              setSelectedCert(c);
              setVerifyRes(null);
            }}
          />

          {/* Issue New Leaf Service Cert Form */}
          <form
            className="qs-card-elevated qs-col"
            style={{ gap: 10 }}
            onSubmit={handleIssue}
          >
            <div className="qs-between">
              <span className="qs-card-title">
                <Plus size={14} style={{ color: "var(--accent)" }} />
                签发新抗量子服务证书 (由中间 CA 实时签署)
              </span>
            </div>

            <div className="qs-kpi-grid-2">
              <label className="qs-field">
                <span className="qs-label">通用名 (CN)</span>
                <input
                  className="qs-input qs-mono"
                  value={cn}
                  onChange={(e) => setCn(e.target.value)}
                  required
                />
              </label>
              <label className="qs-field">
                <span className="qs-label">主体 SAN 列表 (逗号分隔)</span>
                <input
                  className="qs-input qs-mono"
                  value={sansText}
                  onChange={(e) => setSansText(e.target.value)}
                />
              </label>
              <label className="qs-field">
                <span className="qs-label">证书公钥算法</span>
                <select
                  className="qs-select qs-mono"
                  value={keyAlg}
                  onChange={(e) => setKeyAlg(e.target.value)}
                >
                  <option value="ML-DSA-44">ML-DSA-44</option>
                  <option value="ML-DSA-65">ML-DSA-65</option>
                  <option value="ML-DSA-87">ML-DSA-87</option>
                </select>
              </label>
              <label className="qs-field">
                <span className="qs-label">有效期 (天)</span>
                <input
                  type="number"
                  className="qs-input qs-mono"
                  min={30}
                  max={1825}
                  value={validityDays}
                  onChange={(e) => setValidityDays(Number(e.target.value) || 365)}
                />
              </label>
            </div>

            <div className="qs-between">
              <label className="qs-row" style={{ gap: 6, flex: 1, minWidth: 0 }}>
                <span className="qs-label">组织 (O)</span>
                <input
                  className="qs-input"
                  style={{ flex: 1, minWidth: 140, maxWidth: 240 }}
                  value={org}
                  onChange={(e) => setOrg(e.target.value)}
                />
              </label>
              <button type="submit" className="qs-btn primary" disabled={busy}>
                <Plus size={13} />
                {busy ? "签发中..." : "签发服务证书并验链"}
              </button>
            </div>
          </form>
        </section>

        {/* Selected Certificate Details + Chain Verification */}
        <section className="qs-card">
          <div className="qs-card-head">
            <span className="qs-card-title">证书详情与全链验签</span>
            {selectedCert && (
              <span
                className={`qs-pill ${isSelectedActive ? "safe" : "critical"}`}
              >
                {isSelectedActive ? "有效 VALID" : "已吊销 REVOKED"}
              </span>
            )}
          </div>

          {!selectedCert ? (
            <div style={{ color: "var(--text-muted)", fontSize: 12 }}>
              请在左侧拓扑图中选择一个证书节点。
            </div>
          ) : (
            <div className="qs-col" style={{ gap: 10, minWidth: 0 }}>
              <div className="qs-kpi-grid-2">
                <div className="qs-kpi inset">
                  <span className="qs-kpi-label">主体 CN</span>
                  <span
                    className="qs-mono"
                    title={selectedCert.common_name}
                    style={{
                      fontWeight: 600,
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {selectedCert.common_name}
                  </span>
                </div>
                <div className="qs-kpi inset">
                  <span className="qs-kpi-label">签发者 CA</span>
                  <span
                    className="qs-mono"
                    title={selectedCert.issuer_cn}
                    style={{
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {selectedCert.issuer_cn}
                  </span>
                </div>
                <div className="qs-kpi inset">
                  <span className="qs-kpi-label">公钥 / 签名算法</span>
                  <span
                    className="qs-mono"
                    style={{
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {selectedCert.key_algorithm} / {selectedCert.signature_algorithm}
                  </span>
                </div>
                <div className="qs-kpi inset">
                  <span className="qs-kpi-label">载荷尺寸</span>
                  <span className="qs-mono">
                    PK {selectedCert.public_key_bytes} B / Sig {selectedCert.signature_bytes} B
                  </span>
                </div>
              </div>

              <div
                className="qs-mono"
                style={{
                  fontSize: 11,
                  lineHeight: 1.6,
                  color: "var(--text-secondary)",
                  overflowWrap: "anywhere",
                  wordBreak: "break-all",
                }}
              >
                序列号: {selectedCert.serial_number}
                <br />
                有效期: {selectedCert.not_before.slice(0, 10)} 至 {selectedCert.not_after.slice(0, 10)} ({selectedCert.validity_days} 天)
                <br />
                SAN: {(selectedCert.sans || []).join(", ") || "-"}
                <br />
                SHA-256 指纹: {selectedCert.fingerprint_sha256}
              </div>

              <div className="qs-row">
                <button
                  type="button"
                  className="qs-btn primary"
                  onClick={() => handleVerifyChain(selectedCert.cert_id)}
                  disabled={busy}
                >
                  <CheckCircle2 size={13} />
                  全链密码学验签
                </button>
                <button
                  type="button"
                  className="qs-btn danger"
                  disabled={!isSelectedActive || isSelectedRoot || busy}
                  onClick={() => handleRevoke(selectedCert.cert_id)}
                  title={isSelectedRoot ? "根 CA 不可直接吊销" : "加入 CRL 并实测验链拦截"}
                >
                  <Ban size={13} />
                  吊销 (CRL) 并实测拦截
                </button>
              </div>

              {verifyRes && (
                <div
                  className={`qs-banner ${verifyRes.valid ? "safe" : "critical"}`}
                >
                  {verifyRes.valid ? (
                    <ShieldCheck size={16} style={{ flexShrink: 0, marginTop: 1 }} />
                  ) : (
                    <ShieldAlert size={16} style={{ flexShrink: 0, marginTop: 1 }} />
                  )}
                  <div className="qs-col" style={{ gap: 5, width: "100%" }}>
                    <div className="qs-between">
                      <span style={{ fontWeight: 600 }}>{verifyRes.message_zh}</span>
                      <span className="qs-mono" style={{ fontSize: 11 }}>
                        {verifyRes.elapsed_us.toFixed(1)} μs
                      </span>
                    </div>
                    {verifyRes.links.map((lk) => (
                      <div
                        key={lk.cert_id}
                        className="qs-between qs-mono"
                        style={{ fontSize: 11 }}
                      >
                        <span>
                          [{lk.tier}] {lk.common_name}
                        </span>
                        <span
                          style={{
                            color: lk.verified
                              ? "var(--risk-safe)"
                              : "var(--risk-critical)",
                          }}
                        >
                          {lk.verified ? "验签通过" : `拦截 (${lk.status})`}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <CopyCodeBlock
                title="抗量子证书 PEM 导出"
                code={selectedCert.pem_block}
                maxHeight={175}
              />
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
