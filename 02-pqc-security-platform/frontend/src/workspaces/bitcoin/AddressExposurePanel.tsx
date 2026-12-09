import React, { useCallback, useEffect, useState } from "react";
import {
  Dices,
  Eye,
  EyeOff,
  KeyRound,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { bitcoinApi } from "../../api/bitcoinClient";
import { riskColor, riskLabelZh, riskPillClass } from "../../components/VisualCharts";
import type { BtcAddressFormat, BtcKeygenResponse, BtcPqcAlg } from "../../types/bitcoin";
import { shortHex } from "./btcFormat";

const PQC_ALGS: Array<{ id: BtcPqcAlg; note: string }> = [
  { id: "ML-DSA-65", note: "FIPS 204 · NIST L3 · 推荐" },
  { id: "ML-DSA-44", note: "FIPS 204 · NIST L2 · 轻量" },
  { id: "SLH-DSA-128s", note: "FIPS 205 · 无状态哈希签名" },
];

/** Canonical display order + Chinese headline for each script type. */
const FORMAT_META: Record<string, { order: number; headline: string; prefix: string }> = {
  P2PK: { order: 0, headline: "中本聪早期裸公钥", prefix: "<pubkey> OP_CHECKSIG" },
  P2PKH: { order: 1, headline: "1... Base58Check", prefix: "OP_DUP OP_HASH160" },
  P2WPKH: { order: 2, headline: "bc1q... SegWit v0", prefix: "OP_0 <HASH160>" },
  P2TR: { order: 3, headline: "bc1p... 链上裸露 x-only 公钥!", prefix: "OP_1 <x-only P>" },
  P2QRH: { order: 4, headline: "SHA3-256 + PQC 抗量子金库", prefix: "BIP-360" },
};

function formatKey(f: BtcAddressFormat): string {
  const id = (f.format_id || f.label || "").toUpperCase();
  if (id.includes("P2QRH")) return "P2QRH";
  if (id.includes("P2TR") || id.includes("TAPROOT")) return "P2TR";
  if (id.includes("P2WPKH")) return "P2WPKH";
  if (id.includes("P2PKH")) return "P2PKH";
  if (id.includes("P2PK")) return "P2PK";
  return id;
}

function protectionTag(key: string, exposed: boolean): { text: string; cls: string } {
  if (key === "P2QRH") return { text: "SHA3-256 承诺 + 格/哈希签名", cls: "safe" };
  if (exposed) return { text: "静态公钥裸露 → Shor ECDLP", cls: "critical" };
  return { text: "HASH160 隐藏 → 仅 Grover 2^80", cls: "medium" };
}

interface AddressExposurePanelProps {
  onError: (msg: string | null) => void;
  onGenerated?: (res: BtcKeygenResponse) => void;
}

export const AddressExposurePanel: React.FC<AddressExposurePanelProps> = ({
  onError,
  onGenerated,
}) => {
  const [pqcAlg, setPqcAlg] = useState<BtcPqcAlg>("ML-DSA-65");
  const [privInput, setPrivInput] = useState("");
  const [showPriv, setShowPriv] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<BtcKeygenResponse | null>(null);

  const generate = useCallback(
    async (alg: BtcPqcAlg, priv: string) => {
      setBusy(true);
      onError(null);
      try {
        const res = await bitcoinApi.keygenAddresses({
          private_key_hex: priv.trim() ? priv.trim() : null,
          pqc_alg: alg,
        });
        setResult(res);
        onGenerated?.(res);
      } catch (err) {
        onError(err instanceof Error ? err.message : "secp256k1 地址推导失败");
      } finally {
        setBusy(false);
      }
    },
    [onError, onGenerated]
  );

  useEffect(() => {
    generate("ML-DSA-65", "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const formats = [...(result?.formats || [])].sort(
    (a, b) =>
      (FORMAT_META[formatKey(a)]?.order ?? 9) - (FORMAT_META[formatKey(b)]?.order ?? 9)
  );
  const exposedCount = formats.filter((f) => f.pubkey_exposed_at_rest).length;

  return (
    <section className="qs-card">
      <div className="qs-card-head">
        <span className="qs-card-title">
          <span className="qs-btc-section-tag">1</span>
          原生 C++20 secp256k1 全格式地址推导与公钥暴露面透视
        </span>
        <span className="qs-card-subtitle">
          POST /api/v1/bitcoin/keygen-addresses · 4×64-bit limb Jacobian 标量乘 · HASH160 / Bech32 / Bech32m
        </span>
      </div>

      <div className="qs-grid-2">
        {/* Controls */}
        <div className="qs-col" style={{ gap: 10 }}>
          <label className="qs-field">
            <span className="qs-label">secp256k1 私钥 (32 字节 hex，留空则由 CSPRNG 随机生成)</span>
            <input
              className="qs-input qs-mono"
              placeholder="例如 0000…0001 (留空随机)"
              value={privInput}
              maxLength={64}
              onChange={(e) => setPrivInput(e.target.value.replace(/[^0-9a-fA-F]/g, ""))}
            />
          </label>

          <div className="qs-field">
            <span className="qs-label">P2QRH 抗量子签名算法 (承诺进 SHA3-256 见证锚点)</span>
            <div className="qs-tabs" style={{ width: "100%" }}>
              {PQC_ALGS.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  className={`qs-tab ${pqcAlg === a.id ? "active" : ""}`}
                  style={{ flex: 1, justifyContent: "center" }}
                  onClick={() => setPqcAlg(a.id)}
                  title={a.note}
                >
                  {a.id}
                </button>
              ))}
            </div>
            <span className="qs-card-subtitle">
              {PQC_ALGS.find((a) => a.id === pqcAlg)?.note}
            </span>
          </div>

          <div className="qs-row">
            <button
              type="button"
              className="qs-btn primary"
              disabled={busy}
              onClick={() => generate(pqcAlg, privInput)}
            >
              <KeyRound size={13} />
              {busy ? "C++20 推导中..." : "推导全格式地址"}
            </button>
            <button
              type="button"
              className="qs-btn"
              disabled={busy}
              onClick={() => {
                setPrivInput("");
                generate(pqcAlg, "");
              }}
            >
              <Dices size={13} />
              随机新密钥
            </button>
          </div>
        </div>

        {/* Key material */}
        <div className="qs-col" style={{ gap: 10 }}>
          {!result && (
            <div className="qs-card-elevated" style={{ color: "var(--text-muted)", fontSize: 12 }}>
              {busy ? "正在调用 C++20 secp256k1 引擎..." : "尚未生成密钥材料"}
            </div>
          )}
          {result && (
            <div className="qs-card-elevated qs-col" style={{ gap: 8 }}>
              <div className="qs-between">
                <span className="qs-label" style={{ color: "var(--text-primary)" }}>
                  实时密钥材料
                </span>
                <button
                  type="button"
                  className="qs-btn ghost sm"
                  onClick={() => setShowPriv((s) => !s)}
                >
                  {showPriv ? <EyeOff size={12} /> : <Eye size={12} />}
                  {showPriv ? "隐藏私钥" : "显示私钥"}
                </button>
              </div>
              <div className="qs-btc-kv">
                <span>私钥 d</span>
                <span title={showPriv ? result.private_key_hex : undefined}>
                  {showPriv ? result.private_key_hex : "•".repeat(24) + " (已遮蔽)"}
                </span>
                <span>压缩公钥 (33B)</span>
                <span title={result.compressed_pubkey_hex}>
                  {shortHex(result.compressed_pubkey_hex, 18, 10)}
                </span>
                <span>x-only 公钥 (32B)</span>
                <span title={result.xonly_pubkey_hex}>
                  {shortHex(result.xonly_pubkey_hex, 18, 10)}
                </span>
                <span>HASH160 (20B)</span>
                <span>{result.hash160_hex}</span>
                <span>{result.pqc_alg} 公钥</span>
                <span>{result.pqc_pubkey_bytes} B</span>
                <span>SHA3-256 PQC 承诺</span>
                <span title={result.pqc_commitment_sha3_256}>
                  {shortHex(result.pqc_commitment_sha3_256, 18, 10)}
                </span>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Security matrix */}
      <div className="qs-col" style={{ gap: 10 }}>
          <div className="qs-between">
            <span className="qs-label" style={{ color: "var(--text-primary)" }}>
              五种锁定脚本量子安全矩阵 (同一私钥)
            </span>
            {result && (
              <span className="qs-row" style={{ gap: 6 }}>
                <span className="qs-pill critical">
                  <ShieldAlert size={11} />
                  {exposedCount} 种静态暴露公钥
                </span>
                <span className="qs-pill safe">
                  <ShieldCheck size={11} />
                  {formats.length - exposedCount} 种哈希隐藏 / PQC
                </span>
              </span>
            )}
          </div>

          {formats.length === 0 ? (
            <div className="qs-card-elevated" style={{ color: "var(--text-muted)", fontSize: 12 }}>
              {busy
                ? "正在调用 C++20 secp256k1 引擎推导 P2PK / P2PKH / P2WPKH / P2TR / P2QRH ..."
                : "点击「推导全格式地址」生成 secp256k1 + PQC 密钥对并对比五种脚本的公钥暴露面。"}
            </div>
          ) : (
            <div className="qs-btc-matrix">
              {formats.map((f) => {
                const key = formatKey(f);
                const meta = FORMAT_META[key];
                const tag = protectionTag(key, f.pubkey_exposed_at_rest);
                const isPqc = key === "P2QRH";
                return (
                  <div
                    key={f.format_id || f.label}
                    className={`qs-btc-format ${f.pubkey_exposed_at_rest ? "exposed" : ""} ${isPqc ? "pqc" : ""}`}
                    style={{ ["--btc-tone" as string]: riskColor(f.risk_level) }}
                  >
                    <div className="qs-between" style={{ gap: 6 }}>
                      <span className="qs-mono" style={{ fontWeight: 700, fontSize: 13 }}>
                        {key || f.format_id}
                      </span>
                      <span className={`qs-pill ${riskPillClass(f.risk_level)}`}>
                        {riskLabelZh(f.risk_level)}
                      </span>
                    </div>
                    <span style={{ fontSize: 11.5, fontWeight: 600, color: "var(--text-secondary)" }}>
                      {meta?.headline || f.label}
                    </span>
                    <div className="qs-btc-addr" title={f.address_or_script}>
                      {f.address_or_script}
                    </div>
                    <span
                      className={`qs-pill ${tag.cls}`}
                      style={{ whiteSpace: "normal", lineHeight: 1.3 }}
                    >
                      {isPqc ? <Sparkles size={11} /> : f.pubkey_exposed_at_rest ? <ShieldAlert size={11} /> : <ShieldCheck size={11} />}
                      {tag.text}
                    </span>
                    <div className="qs-btc-attack">
                      <b>静态持有 (at rest)</b>
                      <span>{f.at_rest_attack}</span>
                    </div>
                    <div className="qs-btc-attack">
                      <b>花费广播 (in transit)</b>
                      <span>{f.in_transit_attack}</span>
                    </div>
                    <div
                      style={{
                        marginTop: "auto",
                        paddingTop: 6,
                        borderTop: "1px dashed var(--border-hairline)",
                        fontSize: 11,
                        color: isPqc ? "var(--risk-safe)" : "var(--text-secondary)",
                      }}
                    >
                      {f.recommendation}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
      </div>
    </section>
  );
};
