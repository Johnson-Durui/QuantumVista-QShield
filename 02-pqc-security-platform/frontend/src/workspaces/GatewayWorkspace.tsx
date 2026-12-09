import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertOctagon,
  CheckCircle2,
  FileSignature,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Unlock,
} from "lucide-react";
import { qshieldApi } from "../api/client";
import type {
  EnvelopeDecryptResponse,
  EnvelopeEncryptResponse,
  KmsKeyItem,
} from "../types/qshield";
import { GatewaySignaturePanel } from "./GatewaySignaturePanel";
import { GatewayTlsPanel } from "./GatewayTlsPanel";

type GatewayTab = "envelope" | "signature" | "tls";

interface GatewayWorkspaceProps {
  onDataMutated: () => void;
}

const DEFAULT_ENVELOPE_PLAINTEXT = JSON.stringify(
  {
    tx_id: "SETTLE-2026-88421",
    channel: "CROSS-BORDER-CLEAR",
    amount_cny: 18500000.0,
    policy: "CNSA-2.0-HYBRID-CONFIDENTIAL",
  },
  null,
  2
);

export const GatewayWorkspace: React.FC<GatewayWorkspaceProps> = ({
  onDataMutated,
}) => {
  const [tab, setTab] = useState<GatewayTab>("envelope");
  const [keys, setKeys] = useState<KmsKeyItem[]>([]);

  const [encKeyId, setEncKeyId] = useState("");
  const [plaintext, setPlaintext] = useState(DEFAULT_ENVELOPE_PLAINTEXT);
  const [aad, setAad] = useState("tenant=core-bank;region=cn-east-1;v=1");
  const [encResult, setEncResult] = useState<EnvelopeEncryptResponse | null>(
    null
  );
  const [decResult, setDecResult] = useState<EnvelopeDecryptResponse | null>(
    null
  );

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await qshieldApi.listKmsKeys();
        if (!active) return;
        const activeKeys = (res.items || []).filter(
          (k) => k.status.toUpperCase() === "ACTIVE"
        );
        setKeys(activeKeys);
        const hybridKey = activeKeys.find((k) =>
          k.algorithm.toUpperCase().includes("HYBRID")
        );
        if (hybridKey) setEncKeyId(hybridKey.key_id);
      } catch {
        // Backend resolves default keys automatically
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const handleEncrypt = async () => {
    setBusy(true);
    setError(null);
    setDecResult(null);
    try {
      const res = await qshieldApi.envelopeEncrypt({
        plaintext,
        aad,
        key_id: encKeyId || undefined,
      });
      setEncResult(res);
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "混合信封加密失败");
    } finally {
      setBusy(false);
    }
  };

  const handleDecrypt = async (tamper: boolean) => {
    if (!encResult) return;
    setBusy(true);
    setError(null);
    try {
      const res = await qshieldApi.envelopeDecrypt({
        key_id: encResult.key_id,
        key_version: encResult.key_version,
        aad: encResult.aad,
        envelope: encResult.envelope,
        ...(tamper
          ? { tamper_byte_index: 0, tamper_target: "ciphertext" }
          : {}),
      });
      setDecResult(res);
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "混合信封解密请求异常");
    } finally {
      setBusy(false);
    }
  };

  const hybridKeys = keys.filter(
    (k) =>
      k.algorithm.toUpperCase().includes("HYBRID") ||
      k.algorithm.toUpperCase().includes("KEM")
  );
  const signingKeys = keys.filter(
    (k) =>
      k.algorithm.toUpperCase().includes("DSA") ||
      k.algorithm.toUpperCase().includes("SLH")
  );

  return (
    <div className="qs-container">
      <div className="qs-page-head">
        <div>
          <h1 className="qs-page-title">混合加解密与签名网关</h1>
          <p className="qs-page-desc">
            基于 C++20 密码内核的生产级 X25519+ML-KEM-768+AES-256-GCM 混合信封、ML-DSA/SLH-DSA 签章与 TLS 1.3 握手分析
          </p>
        </div>

        <div className="qs-tabs" role="tablist">
          <button
            type="button"
            className={`qs-tab ${tab === "envelope" ? "active" : ""}`}
            onClick={() => setTab("envelope")}
          >
            <Lock size={13} />
            混合信封加解密
          </button>
          <button
            type="button"
            className={`qs-tab ${tab === "signature" ? "active" : ""}`}
            onClick={() => setTab("signature")}
          >
            <FileSignature size={13} />
            抗量子数字签章
          </button>
          <button
            type="button"
            className={`qs-tab ${tab === "tls" ? "active" : ""}`}
            onClick={() => setTab("tls")}
          >
            <Activity size={13} />
            TLS 1.3 混合握手分析
          </button>
        </div>
      </div>

      {error && (
        <div className="qs-banner critical">
          <ShieldAlert size={15} style={{ flexShrink: 0 }} />
          <span>{error}</span>
        </div>
      )}

      {tab === "envelope" && (
        <div className="qs-grid-2">
          <section className="qs-card">
            <div className="qs-card-head">
              <span className="qs-card-title">
                <Lock size={15} style={{ color: "var(--accent)" }} />
                1. 构造明文与关联数据 (X25519 + ML-KEM-768 + AES-256-GCM)
              </span>
            </div>

            <label className="qs-field">
              <span className="qs-label">托管混合加密密钥</span>
              <select
                className="qs-select qs-mono"
                value={encKeyId}
                onChange={(e) => setEncKeyId(e.target.value)}
              >
                <option value="">自动选择默认活跃混合密钥</option>
                {hybridKeys.map((k) => (
                  <option key={k.key_id} value={k.key_id}>
                    {k.alias} ({k.algorithm} v{k.current_version})
                  </option>
                ))}
              </select>
            </label>

            <label className="qs-field">
              <span className="qs-label">
                附加认证数据 AAD (明文传输但受 GCM 标签强保护)
              </span>
              <input
                className="qs-input qs-mono"
                value={aad}
                onChange={(e) => setAad(e.target.value)}
              />
            </label>

            <label className="qs-field">
              <span className="qs-label">业务明文载荷 (任意 JSON / 机密文本)</span>
              <textarea
                className="qs-textarea"
                rows={7}
                value={plaintext}
                onChange={(e) => setPlaintext(e.target.value)}
              />
            </label>

            <div className="qs-row">
              <button
                type="button"
                className="qs-btn primary"
                onClick={handleEncrypt}
                disabled={busy}
              >
                <Lock size={13} />
                {busy ? "封装中..." : "执行混合信封加密"}
              </button>
            </div>
          </section>

          <section className="qs-card">
            <div className="qs-card-head">
              <span className="qs-card-title">
                <Unlock size={15} style={{ color: "var(--teal)" }} />
                2. 密文信封结构与防篡改解密实测
              </span>
              {encResult && (
                <span className="qs-pill safe">
                  {encResult.elapsed_us.toFixed(1)} μs |{" "}
                  {encResult.native_cpp20 ? "C++20 原生" : "标准"}
                </span>
              )}
            </div>

            {!encResult ? (
              <div
                className="qs-card-elevated"
                style={{ color: "var(--text-muted)", fontSize: 12 }}
              >
                点击左侧「执行混合信封加密」后，此处将实时展示 X25519 临时公钥、ML-KEM-768 密文、12B Nonce 与 16B AES-256-GCM 认证标签结构。
              </div>
            ) : (
              <div className="qs-col" style={{ gap: 10 }}>
                <div className="qs-kpi-grid-3">
                  <div className="qs-kpi inset">
                    <span className="qs-kpi-label">X25519 临时公钥</span>
                    <span className="qs-mono" style={{ fontWeight: 600 }}>
                      {encResult.byte_breakdown.x25519_pk_bytes} B
                    </span>
                  </div>
                  <div className="qs-kpi inset">
                    <span className="qs-kpi-label">ML-KEM-768 密文</span>
                    <span className="qs-mono" style={{ fontWeight: 600 }}>
                      {encResult.byte_breakdown.mlkem_ct_bytes} B
                    </span>
                  </div>
                  <div className="qs-kpi inset">
                    <span className="qs-kpi-label">信封总字节</span>
                    <span
                      className="qs-mono"
                      style={{ fontWeight: 600, color: "var(--accent)" }}
                    >
                      {encResult.byte_breakdown.total_envelope_bytes} B
                    </span>
                  </div>
                </div>

                <pre className="qs-code-block" style={{ maxHeight: 170 }}>
{`key_alias:        ${encResult.key_alias} (v${encResult.key_version})
x25519_eph_pk:    ${encResult.envelope.x25519_ephemeral_pk_hex}
nonce_12B:        ${encResult.envelope.nonce_hex}
gcm_auth_tag_16B: ${encResult.envelope.auth_tag_hex}
mlkem768_ct_b64:  ${encResult.envelope.mlkem_ciphertext_b64.slice(0, 68)}...
ciphertext_b64:   ${encResult.envelope.ciphertext_b64.slice(0, 68)}${encResult.envelope.ciphertext_b64.length > 68 ? "..." : ""}`}
                </pre>

                <div className="qs-row">
                  <button
                    type="button"
                    className="qs-btn primary"
                    onClick={() => handleDecrypt(false)}
                    disabled={busy}
                  >
                    <CheckCircle2 size={13} />
                    正常解密验证
                  </button>
                  <button
                    type="button"
                    className="qs-btn danger"
                    onClick={() => handleDecrypt(true)}
                    disabled={busy}
                  >
                    <AlertOctagon size={13} />
                    篡改 1 字节密文实测认证拒绝
                  </button>
                </div>

                {decResult && (
                  <div
                    className={`qs-banner ${decResult.authenticated ? "safe" : "critical"}`}
                  >
                    {decResult.authenticated ? (
                      <ShieldCheck
                        size={16}
                        style={{ flexShrink: 0, marginTop: 1 }}
                      />
                    ) : (
                      <ShieldAlert
                        size={16}
                        style={{ flexShrink: 0, marginTop: 1 }}
                      />
                    )}
                    <div className="qs-col" style={{ gap: 6, width: "100%" }}>
                      <div className="qs-between">
                        <span style={{ fontWeight: 600 }}>
                          {decResult.message_zh}
                        </span>
                        <span className="qs-mono" style={{ fontSize: 11 }}>
                          HTTP {decResult.http_status} |{" "}
                          {decResult.elapsed_us.toFixed(1)} μs
                        </span>
                      </div>
                      {decResult.authenticated &&
                        decResult.plaintext !== undefined && (
                          <pre className="qs-code-block" style={{ maxHeight: 120 }}>
                            {decResult.plaintext}
                          </pre>
                        )}
                      {!decResult.authenticated && (
                        <div className="qs-mono" style={{ fontSize: 11 }}>
                          error_code:{" "}
                          {decResult.error_code || "AEAD_TAG_MISMATCH"} |
                          tampered_target:{" "}
                          {decResult.tampered_target || "ciphertext"}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </section>
        </div>
      )}

      {tab === "signature" && (
        <GatewaySignaturePanel
          signingKeys={signingKeys}
          onDataMutated={onDataMutated}
          onError={setError}
        />
      )}

      {tab === "tls" && <GatewayTlsPanel />}
    </div>
  );
};
