import React from "react";
import { FileKey2, ShieldAlert, ShieldCheck } from "lucide-react";
import { riskLabelZh, riskPillClass } from "../components/VisualCharts";
import type { CertInspectResult, ScannerPresetCert } from "../types/qshield";

interface ScannerCertPanelProps {
  certs: ScannerPresetCert[];
  pemText: string;
  certResult: CertInspectResult | null;
  busy: boolean;
  onChangePem: (pem: string) => void;
  onInspect: () => void;
}

export const ScannerCertPanel: React.FC<ScannerCertPanelProps> = ({
  certs,
  pemText,
  certResult,
  busy,
  onChangePem,
  onInspect,
}) => {
  return (
    <section className="qs-card">
      <div className="qs-card-head">
        <span className="qs-card-title">
          <FileKey2 size={15} style={{ color: "var(--accent)" }} />
          X.509 / PQC PEM 证书量子脆弱性解析
        </span>
        <div className="qs-row">
          {certs.map((c) => (
            <button
              key={c.id}
              type="button"
              className="qs-btn sm"
              onClick={() => onChangePem(c.pem_text)}
            >
              {c.title}
            </button>
          ))}
        </div>
      </div>

      <textarea
        className="qs-textarea"
        rows={7}
        value={pemText}
        onChange={(e) => onChangePem(e.target.value)}
        placeholder="粘贴 -----BEGIN CERTIFICATE----- PEM 证书内容..."
      />

      <div className="qs-between">
        <span className="qs-card-subtitle">
          自动提取公钥算法、位长、签名套件、SHA-256 指纹与 Shor/Grover 迁移建议
        </span>
        <button
          type="button"
          className="qs-btn primary"
          onClick={onInspect}
          disabled={busy}
        >
          <FileKey2 size={13} />
          {busy ? "解析中..." : "解析 PEM 证书"}
        </button>
      </div>

      {certResult && (
        <div className="qs-card-elevated qs-col" style={{ gap: 10 }}>
          <div className="qs-between">
            <span className="qs-card-title">
              {certResult.quantum_vulnerable ? (
                <ShieldAlert size={15} style={{ color: "var(--risk-critical)" }} />
              ) : (
                <ShieldCheck size={15} style={{ color: "var(--risk-safe)" }} />
              )}
              {certResult.subject}
            </span>
            <span className={`qs-pill ${riskPillClass(certResult.quantum_risk)}`}>
              {riskLabelZh(certResult.quantum_risk)} ({certResult.quantum_risk})
            </span>
          </div>
          <div className="qs-kpi-grid-4">
            <div className="qs-kpi inset">
              <span className="qs-kpi-label">公钥算法与强度</span>
              <span className="qs-mono" style={{ fontWeight: 600 }}>
                {certResult.public_key_algorithm} ({certResult.key_size_bits} bit)
              </span>
            </div>
            <div className="qs-kpi inset">
              <span className="qs-kpi-label">签名算法</span>
              <span className="qs-mono" style={{ fontWeight: 600 }}>
                {certResult.signature_algorithm}
              </span>
            </div>
            <div className="qs-kpi inset">
              <span className="qs-kpi-label">序列号</span>
              <span className="qs-mono">{certResult.serial_number}</span>
            </div>
            <div className="qs-kpi inset">
              <span className="qs-kpi-label">推荐替换方案</span>
              <span className="qs-mono" style={{ color: "var(--accent)" }}>
                {certResult.recommended_replacement}
              </span>
            </div>
          </div>
          <div
            className="qs-mono"
            style={{ fontSize: 11, color: "var(--text-secondary)" }}
          >
            签发者: {certResult.issuer} | 有效期: {certResult.not_before} 至{" "}
            {certResult.not_after} | SHA-256: {certResult.sha256_fingerprint}
          </div>
          <div
            className={`qs-banner ${certResult.quantum_vulnerable ? "high" : "safe"}`}
          >
            <span>
              威胁向量 ({certResult.attack_vector}):{" "}
              {certResult.migration_guidance_zh}
            </span>
          </div>
        </div>
      )}
    </section>
  );
};
