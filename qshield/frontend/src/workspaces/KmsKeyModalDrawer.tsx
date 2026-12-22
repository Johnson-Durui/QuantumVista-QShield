import React, { useState } from "react";
import { KeyRound, Plus, X } from "lucide-react";
import { CopyCodeBlock } from "../components/DiffCodeBlock";
import type { KmsKeyItem } from "../types/qshield";

const KMS_ALGORITHMS = [
  { id: "HYBRID-X25519-ML-KEM-768", label: "HYBRID-X25519-ML-KEM-768 (混合信封加密)" },
  { id: "ML-KEM-512", label: "ML-KEM-512 (NIST FIPS 203 Level 1)" },
  { id: "ML-KEM-768", label: "ML-KEM-768 (NIST FIPS 203 Level 3)" },
  { id: "ML-KEM-1024", label: "ML-KEM-1024 (NIST FIPS 203 Level 5)" },
  { id: "ML-DSA-44", label: "ML-DSA-44 (NIST FIPS 204 Level 2)" },
  { id: "ML-DSA-65", label: "ML-DSA-65 (NIST FIPS 204 Level 3)" },
  { id: "ML-DSA-87", label: "ML-DSA-87 (NIST FIPS 204 Level 5)" },
  { id: "SLH-DSA-SHAKE-128f", label: "SLH-DSA-SHAKE-128f (NIST FIPS 205 哈希签名)" },
];

interface CreateKeyModalProps {
  open: boolean;
  busy: boolean;
  onClose: () => void;
  onSubmit: (payload: {
    alias: string;
    algorithm: string;
    purpose: string;
    description: string;
  }) => Promise<void>;
}

export const CreateKeyModal: React.FC<CreateKeyModalProps> = ({
  open,
  busy,
  onClose,
  onSubmit,
}) => {
  const [alias, setAlias] = useState("prod-settlement-mlkem768");
  const [algorithm, setAlgorithm] = useState("HYBRID-X25519-ML-KEM-768");
  const [purpose, setPurpose] = useState("ENVELOPE_ENCRYPTION");
  const [description, setDescription] = useState("核心业务网关抗量子信封主密钥");

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!alias.trim()) return;
    await onSubmit({
      alias: alias.trim(),
      algorithm,
      purpose,
      description: description.trim(),
    });
  };

  return (
    <div
      className="qs-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="新建 PQC 托管密钥"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <form className="qs-modal" onSubmit={handleSubmit}>
        <div className="qs-drawer-head">
          <span className="qs-card-title">
            <KeyRound size={15} style={{ color: "var(--accent)" }} />
            新建抗量子托管密钥
          </span>
          <button type="button" className="qs-icon-btn" onClick={onClose}>
            <X size={14} />
          </button>
        </div>

        <div className="qs-col" style={{ padding: 16, gap: 12 }}>
          <label className="qs-field">
            <span className="qs-label">密钥别名 (Alias)</span>
            <input
              className="qs-input qs-mono"
              value={alias}
              onChange={(e) => setAlias(e.target.value)}
              required
              placeholder="例如: core-api-hybrid-kem"
            />
          </label>

          <label className="qs-field">
            <span className="qs-label">抗量子密码算法 (由 C++20 内核真机生成)</span>
            <select
              className="qs-select qs-mono"
              value={algorithm}
              onChange={(e) => {
                const alg = e.target.value;
                setAlgorithm(alg);
                if (alg.includes("DSA")) {
                  setPurpose("DIGITAL_SIGNATURE");
                } else if (alg.includes("HYBRID")) {
                  setPurpose("ENVELOPE_ENCRYPTION");
                } else {
                  setPurpose("KEY_ENCAPSULATION");
                }
              }}
            >
              {KMS_ALGORITHMS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>

          <label className="qs-field">
            <span className="qs-label">密钥用途</span>
            <select
              className="qs-select qs-mono"
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
            >
              <option value="ENVELOPE_ENCRYPTION">ENVELOPE_ENCRYPTION (混合信封加密)</option>
              <option value="KEY_ENCAPSULATION">KEY_ENCAPSULATION (密钥封装 KEM)</option>
              <option value="DIGITAL_SIGNATURE">DIGITAL_SIGNATURE (数字签章/验签)</option>
              <option value="CA_ROOT_SIGNING">CA_ROOT_SIGNING (PKI 证书签发)</option>
            </select>
          </label>

          <label className="qs-field">
            <span className="qs-label">业务归属说明</span>
            <input
              className="qs-input"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>

          <div className="qs-row" style={{ justifyContent: "flex-end", marginTop: 4 }}>
            <button type="button" className="qs-btn" onClick={onClose}>
              取消
            </button>
            <button type="submit" className="qs-btn primary" disabled={busy}>
              <Plus size={13} />
              {busy ? "生成中..." : "签发并持久化密钥"}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
};

interface KeyDetailDrawerProps {
  item: KmsKeyItem | null;
  onClose: () => void;
}

export const KeyDetailDrawer: React.FC<KeyDetailDrawerProps> = ({
  item,
  onClose,
}) => {
  if (!item) return null;

  return (
    <div
      className="qs-drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="公钥与版本详情"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="qs-drawer">
        <div className="qs-drawer-head">
          <div className="qs-col" style={{ gap: 2 }}>
            <span className="qs-card-title qs-mono">{item.alias}</span>
            <span className="qs-card-subtitle qs-mono">{item.key_id}</span>
          </div>
          <button type="button" className="qs-icon-btn" onClick={onClose}>
            <X size={14} />
          </button>
        </div>

        <div className="qs-drawer-body">
          <div className="qs-kpi-grid-2">
            <div className="qs-kpi inset">
              <span className="qs-kpi-label">算法与 NIST 等级</span>
              <span className="qs-mono" style={{ fontWeight: 600 }}>
                {item.algorithm} (L{item.nist_level})
              </span>
            </div>
            <div className="qs-kpi inset">
              <span className="qs-kpi-label">状态 / 当前版本</span>
              <span className="qs-mono" style={{ fontWeight: 600 }}>
                {item.status} / v{item.current_version}
              </span>
            </div>
            <div className="qs-kpi inset">
              <span className="qs-kpi-label">公钥尺寸</span>
              <span className="qs-mono">{item.pk_bytes.toLocaleString()} Bytes</span>
            </div>
            <div className="qs-kpi inset">
              <span className="qs-kpi-label">私钥托管尺寸</span>
              <span className="qs-mono">{item.sk_bytes.toLocaleString()} Bytes</span>
            </div>
          </div>

          <CopyCodeBlock
            title="SHA-256 公钥指纹"
            code={item.fingerprint_sha256}
            maxHeight={72}
          />

          <CopyCodeBlock
            title={`当前版本 (v${item.current_version}) 公钥十六进制材料`}
            code={item.public_key_hex}
            maxHeight={180}
          />

          <div className="qs-col" style={{ gap: 6 }}>
            <span className="qs-label">历史密钥版本（保留历史版本以支持旧密文平滑解密）</span>
            <div className="qs-table-wrap">
              <table className="qs-table">
                <thead>
                  <tr>
                    <th>版本</th>
                    <th>状态</th>
                    <th>公钥字节</th>
                    <th>SHA-256 指纹</th>
                  </tr>
                </thead>
                <tbody>
                  {(item.versions || []).map((v) => (
                    <tr key={v.version}>
                      <td className="qs-mono">v{v.version}</td>
                      <td>
                        <span
                          className={`qs-pill ${v.status === "ACTIVE" ? "safe" : "medium"}`}
                        >
                          {v.status}
                        </span>
                      </td>
                      <td className="qs-mono">{v.pk_bytes} B</td>
                      <td className="qs-mono" style={{ fontSize: 11 }}>
                        {v.fingerprint_sha256.slice(0, 22)}...
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
