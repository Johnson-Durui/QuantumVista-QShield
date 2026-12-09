import React, { useState } from "react";
import {
  AlertOctagon,
  CheckCircle2,
  FileSignature,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { qshieldApi } from "../api/client";
import type {
  GatewaySignResponse,
  GatewayVerifyResponse,
  KmsKeyItem,
} from "../types/qshield";

const DEFAULT_SIGN_MESSAGE =
  "QShield Release Artifact Manifest v2.0.0 | sha3_256=e3b0c44298fc1c149afbf4c8996fb924 | env=production";

interface GatewaySignaturePanelProps {
  signingKeys: KmsKeyItem[];
  onDataMutated: () => void;
  onError: (msg: string | null) => void;
}

export const GatewaySignaturePanel: React.FC<GatewaySignaturePanelProps> = ({
  signingKeys,
  onDataMutated,
  onError,
}) => {
  const defaultKey = signingKeys.find((k) =>
    k.algorithm.toUpperCase().includes("ML-DSA")
  );
  const [sigKeyId, setSigKeyId] = useState(defaultKey?.key_id || "");
  const [sigAlgorithm, setSigAlgorithm] = useState(
    defaultKey?.algorithm || "ML-DSA-65"
  );
  const [signMessage, setSignMessage] = useState(DEFAULT_SIGN_MESSAGE);
  const [signResult, setSignResult] = useState<GatewaySignResponse | null>(null);
  const [verifyMessage, setVerifyMessage] = useState(DEFAULT_SIGN_MESSAGE);
  const [verifyResult, setVerifyResult] =
    useState<GatewayVerifyResponse | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSign = async () => {
    setBusy(true);
    onError(null);
    setVerifyResult(null);
    try {
      const res = await qshieldApi.gatewaySign({
        message: signMessage,
        key_id: sigKeyId || undefined,
        algorithm: sigKeyId ? undefined : sigAlgorithm,
      });
      setSignResult(res);
      setVerifyMessage(signMessage);
      onDataMutated();
    } catch (err) {
      onError(err instanceof Error ? err.message : "抗量子数字签章失败");
    } finally {
      setBusy(false);
    }
  };

  const handleVerify = async (overrideMsg?: string) => {
    if (!signResult) return;
    const msgToCheck = overrideMsg ?? verifyMessage;
    if (overrideMsg !== undefined) setVerifyMessage(overrideMsg);
    setBusy(true);
    onError(null);
    try {
      const res = await qshieldApi.gatewayVerify({
        message: msgToCheck,
        signature_b64: signResult.signature_b64,
        key_id: signResult.key_id,
        key_version: signResult.key_version,
        public_key_hex: signResult.public_key_hex,
        algorithm: signResult.algorithm,
      });
      setVerifyResult(res);
      onDataMutated();
    } catch (err) {
      onError(err instanceof Error ? err.message : "签章核验请求失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="qs-grid-2">
      <section className="qs-card">
        <div className="qs-card-head">
          <span className="qs-card-title">
            <FileSignature size={15} style={{ color: "var(--accent)" }} />
            1. 生成抗量子数字签章 (FIPS 204 ML-DSA / FIPS 205 SLH-DSA)
          </span>
        </div>

        <div className="qs-grid-2">
          <label className="qs-field">
            <span className="qs-label">托管签名密钥</span>
            <select
              className="qs-select qs-mono"
              value={sigKeyId}
              onChange={(e) => {
                const id = e.target.value;
                setSigKeyId(id);
                const found = signingKeys.find((k) => k.key_id === id);
                if (found) setSigAlgorithm(found.algorithm);
              }}
            >
              <option value="">按算法自动匹配默认密钥</option>
              {signingKeys.map((k) => (
                <option key={k.key_id} value={k.key_id}>
                  {k.alias} ({k.algorithm})
                </option>
              ))}
            </select>
          </label>

          <label className="qs-field">
            <span className="qs-label">签名算法套件</span>
            <select
              className="qs-select qs-mono"
              value={sigAlgorithm}
              disabled={Boolean(sigKeyId)}
              onChange={(e) => setSigAlgorithm(e.target.value)}
            >
              <option value="ML-DSA-44">ML-DSA-44 (Level 2)</option>
              <option value="ML-DSA-65">ML-DSA-65 (Level 3)</option>
              <option value="ML-DSA-87">ML-DSA-87 (Level 5)</option>
              <option value="SLH-DSA-SHAKE-128f">SLH-DSA-SHAKE-128f</option>
            </select>
          </label>
        </div>

        <label className="qs-field">
          <span className="qs-label">待签名消息原文 / 发布清单</span>
          <textarea
            className="qs-textarea"
            rows={6}
            value={signMessage}
            onChange={(e) => setSignMessage(e.target.value)}
          />
        </label>

        <div className="qs-row">
          <button
            type="button"
            className="qs-btn primary"
            onClick={handleSign}
            disabled={busy}
          >
            <FileSignature size={13} />
            {busy ? "签章中..." : "生成抗量子数字签章"}
          </button>
        </div>
      </section>

      <section className="qs-card">
        <div className="qs-card-head">
          <span className="qs-card-title">
            <ShieldCheck size={15} style={{ color: "var(--teal)" }} />
            2. 签章详情与篡改拦截核验
          </span>
          {signResult && (
            <span className="qs-pill safe">
              {signResult.algorithm} | {signResult.signature_bytes.toLocaleString()} B |{" "}
              {signResult.elapsed_us.toFixed(1)} μs
            </span>
          )}
        </div>

        {!signResult ? (
          <div
            className="qs-card-elevated"
            style={{ color: "var(--text-muted)", fontSize: 12 }}
          >
            先在左侧生成抗量子签章，再在此处对原文执行真实密码学验签，或修改 1 个字符验证篡改立即拦截。
          </div>
        ) : (
          <div className="qs-col" style={{ gap: 10 }}>
            <pre className="qs-code-block" style={{ maxHeight: 118 }}>
{`key_alias:     ${signResult.key_alias} (v${signResult.key_version})
sha3_256:      ${signResult.message_sha3_256}
signature_b64: ${signResult.signature_b64.slice(0, 76)}...`}
            </pre>

            <label className="qs-field">
              <span className="qs-label">
                待验签消息（可修改任意字符测试验签失败）
              </span>
              <textarea
                className="qs-textarea"
                rows={4}
                value={verifyMessage}
                onChange={(e) => setVerifyMessage(e.target.value)}
              />
            </label>

            <div className="qs-row">
              <button
                type="button"
                className="qs-btn primary"
                onClick={() => handleVerify()}
                disabled={busy}
              >
                <CheckCircle2 size={13} />
                执行实时验签
              </button>
              <button
                type="button"
                className="qs-btn danger"
                onClick={() => handleVerify(`${signMessage} [TAMPERED]`)}
                disabled={busy}
              >
                <AlertOctagon size={13} />
                篡改 1 字符并实测验签拒绝
              </button>
            </div>

            {verifyResult && (
              <div
                className={`qs-banner ${verifyResult.verified ? "safe" : "critical"}`}
              >
                {verifyResult.verified ? (
                  <ShieldCheck size={16} style={{ flexShrink: 0 }} />
                ) : (
                  <ShieldAlert size={16} style={{ flexShrink: 0 }} />
                )}
                <div className="qs-col" style={{ gap: 2 }}>
                  <span style={{ fontWeight: 600 }}>
                    {verifyResult.message_zh}
                  </span>
                  <span className="qs-mono" style={{ fontSize: 11 }}>
                    algorithm: {verifyResult.algorithm} | verified:{" "}
                    {String(verifyResult.verified)} |{" "}
                    {verifyResult.elapsed_us.toFixed(1)} μs
                  </span>
                </div>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
};
