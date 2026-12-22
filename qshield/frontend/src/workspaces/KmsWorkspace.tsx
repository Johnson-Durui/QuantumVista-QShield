import React, { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  Ban,
  CheckCircle2,
  Eye,
  KeyRound,
  Plus,
  RefreshCw,
  RotateCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { qshieldApi } from "../api/client";
import type {
  AuditEventItem,
  KmsAuditVerifyResponse,
  KmsKeyItem,
} from "../types/qshield";
import { CreateKeyModal, KeyDetailDrawer } from "./KmsKeyModalDrawer";

interface KmsWorkspaceProps {
  onDataMutated: () => void;
}

export const KmsWorkspace: React.FC<KmsWorkspaceProps> = ({ onDataMutated }) => {
  const [keys, setKeys] = useState<KmsKeyItem[]>([]);
  const [auditItems, setAuditItems] = useState<AuditEventItem[]>([]);
  const [chainValid, setChainValid] = useState(true);
  const [verifyReport, setVerifyReport] =
    useState<KmsAuditVerifyResponse | null>(null);
  const [selectedKey, setSelectedKey] = useState<KmsKeyItem | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [keysRes, auditRes] = await Promise.all([
        qshieldApi.listKmsKeys(),
        qshieldApi.listKmsAudit(40),
      ]);
      setKeys(keysRes.items || []);
      setAuditItems(auditRes.items || []);
      setChainValid(Boolean(auditRes.chain_valid));
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载 KMS 托管密钥失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreate = async (payload: {
    alias: string;
    algorithm: string;
    purpose: string;
    description: string;
  }) => {
    setBusyId("create");
    setError(null);
    try {
      await qshieldApi.createKmsKey(payload);
      setCreateOpen(false);
      await loadAll();
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建密钥失败");
    } finally {
      setBusyId(null);
    }
  };

  const handleRotate = async (keyId: string) => {
    setBusyId(`rotate-${keyId}`);
    setError(null);
    try {
      const res = await qshieldApi.rotateKmsKey(keyId);
      if (selectedKey?.key_id === keyId) setSelectedKey(res.key);
      await loadAll();
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "密钥轮换失败");
    } finally {
      setBusyId(null);
    }
  };

  const handleRevoke = async (keyId: string) => {
    setBusyId(`revoke-${keyId}`);
    setError(null);
    try {
      const res = await qshieldApi.revokeKmsKey(keyId);
      if (selectedKey?.key_id === keyId) setSelectedKey(res.key);
      await loadAll();
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "吊销密钥失败");
    } finally {
      setBusyId(null);
    }
  };

  const handleVerifyChain = async () => {
    setBusyId("verify-chain");
    setError(null);
    try {
      const res = await qshieldApi.verifyKmsAudit();
      setVerifyReport(res);
      setChainValid(res.valid);
      onDataMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "审计链验真失败");
    } finally {
      setBusyId(null);
    }
  };

  const activeCount = keys.filter((k) => k.status.toUpperCase() === "ACTIVE").length;
  const revokedCount = keys.length - activeCount;

  return (
    <div className="qs-container">
      <div className="qs-page-head">
        <div>
          <h1 className="qs-page-title">PQC 密钥托管中心</h1>
          <p className="qs-page-desc">
            全生命周期托管 ML-KEM / ML-DSA / SLH-DSA / 混合抗量子密钥，所有操作写入不可篡改 SHA-256 哈希链
          </p>
        </div>
        <div className="qs-row">
          <button type="button" className="qs-btn" onClick={loadAll} disabled={loading}>
            <RefreshCw size={13} />
            刷新列表
          </button>
          <button
            type="button"
            className="qs-btn primary"
            onClick={() => setCreateOpen(true)}
          >
            <Plus size={13} />
            新建 PQC 密钥
          </button>
        </div>
      </div>

      {error && (
        <div className="qs-banner critical">
          <ShieldAlert size={15} style={{ flexShrink: 0 }} />
          <span>{error}</span>
        </div>
      )}

      {/* KMS Summary Strip */}
      <div className="qs-kpi-grid-4">
        <div className="qs-kpi">
          <span className="qs-kpi-label">托管密钥总数</span>
          <span className="qs-kpi-value">{keys.length}</span>
          <span className="qs-kpi-sub">启用 {activeCount} / 已吊销 {revokedCount}</span>
        </div>
        <div className="qs-kpi">
          <span className="qs-kpi-label">密钥生成后端</span>
          <span className="qs-kpi-value" style={{ fontSize: 15 }}>C++20 密码内核</span>
          <span className="qs-kpi-sub">NIST FIPS 203 / 204 / 205</span>
        </div>
        <div className="qs-kpi">
          <span className="qs-kpi-label">审计链记录数</span>
          <span className="qs-kpi-value">{auditItems.length}</span>
          <span className="qs-kpi-sub">实时串联防篡改</span>
        </div>
        <div className="qs-kpi">
          <span className="qs-kpi-label">哈希链密码学校验</span>
          <span
            className="qs-kpi-value"
            style={{
              fontSize: 15,
              color: chainValid ? "var(--risk-safe)" : "var(--risk-critical)",
            }}
          >
            {chainValid ? "完整性验证通过" : "检测到链断裂"}
          </span>
          <span className="qs-kpi-sub">SHA-256 逐条链接校验</span>
        </div>
      </div>

      {/* Managed Keys Table */}
      <section className="qs-card">
        <div className="qs-card-head">
          <span className="qs-card-title">
            <KeyRound size={15} style={{ color: "var(--accent)" }} />
            托管抗量子密钥清单
          </span>
          <span className="qs-card-subtitle">
            支持在线版本轮换 (版本号 +1 且保留历史解密材料) 与立即吊销
          </span>
        </div>

        <div className="qs-table-wrap">
          <table className="qs-table">
            <thead>
              <tr>
                <th>密钥别名 / ID</th>
                <th>密码算法</th>
                <th>版本</th>
                <th>状态</th>
                <th>公钥字节</th>
                <th>SHA-256 指纹</th>
                <th>生命周期操作</th>
              </tr>
            </thead>
            <tbody>
              {keys.map((k) => {
                const isActive = k.status.toUpperCase() === "ACTIVE";
                return (
                  <tr key={k.key_id}>
                    <td>
                      <div className="qs-mono" style={{ fontWeight: 600 }}>
                        {k.alias}
                      </div>
                      <div className="qs-mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                        {k.key_id}
                      </div>
                    </td>
                    <td>
                      <span className="qs-pill teal">{k.algorithm}</span>
                    </td>
                    <td className="qs-mono">v{k.current_version}</td>
                    <td>
                      <span className={`qs-pill ${isActive ? "safe" : "critical"}`}>
                        {isActive ? "启用" : "已吊销"}
                      </span>
                    </td>
                    <td className="qs-mono">{k.pk_bytes.toLocaleString()} B</td>
                    <td className="qs-mono" style={{ fontSize: 11, color: "var(--text-secondary)" }}>
                      {k.fingerprint_sha256.slice(0, 20)}...
                    </td>
                    <td>
                      <div className="qs-row" style={{ gap: 6 }}>
                        <button
                          type="button"
                          className="qs-btn sm"
                          onClick={() => setSelectedKey(k)}
                        >
                          <Eye size={12} />
                          公钥详情
                        </button>
                        <button
                          type="button"
                          className="qs-btn sm"
                          disabled={!isActive || busyId === `rotate-${k.key_id}`}
                          onClick={() => handleRotate(k.key_id)}
                        >
                          <RotateCw size={12} />
                          轮换 +1
                        </button>
                        <button
                          type="button"
                          className="qs-btn danger sm"
                          disabled={!isActive || busyId === `revoke-${k.key_id}`}
                          onClick={() => handleRevoke(k.key_id)}
                        >
                          <Ban size={12} />
                          吊销
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Tamper-Evident SHA-256 Hash-Chained Audit Log */}
      <section className="qs-card">
        <div className="qs-card-head">
          <div className="qs-col" style={{ gap: 2 }}>
            <span className="qs-card-title">
              <ShieldCheck size={15} style={{ color: "var(--accent)" }} />
              SHA-256 哈希链防篡改审计日志
            </span>
            <span className="qs-card-subtitle">
              每条审计记录以 prev_hash 与当前内容联合计算 entry_hash，任意篡改即时暴露
            </span>
          </div>
          <button
            type="button"
            className="qs-btn primary"
            onClick={handleVerifyChain}
            disabled={busyId === "verify-chain"}
          >
            <CheckCircle2 size={13} />
            {busyId === "verify-chain" ? "验真中..." : "全链密码学验真"}
          </button>
        </div>

        {verifyReport && (
          <div className={`qs-banner ${verifyReport.valid ? "safe" : "critical"}`}>
            <ShieldCheck size={15} style={{ flexShrink: 0, marginTop: 1 }} />
            <div className="qs-col" style={{ gap: 3 }}>
              <span style={{ fontWeight: 600 }}>{verifyReport.message_zh}</span>
              <span className="qs-mono" style={{ fontSize: 11, color: "var(--text-secondary)" }}>
                已核验 {verifyReport.entries_checked} 条记录 | 创世摘要 {verifyReport.genesis_hash.slice(0, 16)} | 链头摘要 {verifyReport.head_hash.slice(0, 20)}
              </span>
            </div>
          </div>
        )}

        <div className="qs-table-wrap">
          <table className="qs-table">
            <thead>
              <tr>
                <th>序号</th>
                <th>时间</th>
                <th>操作</th>
                <th>资源对象</th>
                <th>详情</th>
                <th>SHA-256 哈希链链接 (prev_hash / entry_hash)</th>
              </tr>
            </thead>
            <tbody>
              {auditItems.map((ev) => (
                <tr key={`${ev.seq}-${ev.entry_hash}`}>
                  <td className="qs-mono">#{ev.seq}</td>
                  <td className="qs-mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                    {ev.timestamp.replace("T", " ").slice(0, 19)}
                  </td>
                  <td>
                    <span className="qs-pill teal">{ev.action}</span>
                  </td>
                  <td className="qs-mono" style={{ fontSize: 11.5 }}>
                    {ev.resource_id}
                  </td>
                  <td>{ev.detail_zh}</td>
                  <td>
                    <span className="qs-row" style={{ gap: 5, flexWrap: "nowrap" }}>
                      <span className="qs-hash-chip">{ev.prev_hash.slice(0, 10)}</span>
                      <ArrowRight size={12} style={{ color: "var(--accent)", flexShrink: 0 }} />
                      <span
                        className="qs-hash-chip"
                        style={{ borderColor: "var(--border-accent)", color: "var(--text-primary)" }}
                      >
                        {ev.entry_hash.slice(0, 14)}
                      </span>
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <CreateKeyModal
        open={createOpen}
        busy={busyId === "create"}
        onClose={() => setCreateOpen(false)}
        onSubmit={handleCreate}
      />

      <KeyDetailDrawer
        item={selectedKey}
        onClose={() => setSelectedKey(null)}
      />
    </div>
  );
};
