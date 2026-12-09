import React, { useEffect, useState } from "react";
import { Activity, Play, ShieldCheck } from "lucide-react";
import { qshieldApi } from "../api/client";
import { TlsHandshakeBarChart } from "../components/VisualCharts";
import type { TlsHandshakeResponse } from "../types/qshield";

export const GatewayTlsPanel: React.FC = () => {
  const [iterations, setIterations] = useState(12);
  const [mtuBytes, setMtuBytes] = useState(1500);
  const [result, setResult] = useState<TlsHandshakeResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runAnalysis = async (iters = iterations, mtu = mtuBytes) => {
    setBusy(true);
    setError(null);
    try {
      const res = await qshieldApi.tlsHandshake({
        iterations: iters,
        mtu_bytes: mtu,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "TLS 1.3 握手实测失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    runAnalysis(12, 1500);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <section className="qs-card">
      <div className="qs-card-head">
        <div className="qs-col" style={{ gap: 2 }}>
          <span className="qs-card-title">
            <Activity size={15} style={{ color: "var(--accent)" }} />
            TLS 1.3 抗量子混合握手字节与微秒延迟分析
          </span>
          <span className="qs-card-subtitle">
            由 C++20 密码内核真实执行经典 X25519 与 X25519+ML-KEM-768/1024 + ML-DSA-65 全流程握手计算
          </span>
        </div>

        <div className="qs-row">
          <label className="qs-row" style={{ gap: 6, fontSize: 11.5 }}>
            <span style={{ color: "var(--text-secondary)" }}>采样轮数</span>
            <input
              type="number"
              className="qs-input qs-mono"
              style={{ width: 72 }}
              min={5}
              max={100}
              value={iterations}
              onChange={(e) => setIterations(Math.max(5, Number(e.target.value) || 12))}
            />
          </label>
          <label className="qs-row" style={{ gap: 6, fontSize: 11.5 }}>
            <span style={{ color: "var(--text-secondary)" }}>MTU (B)</span>
            <input
              type="number"
              className="qs-input qs-mono"
              style={{ width: 82 }}
              min={576}
              max={9000}
              value={mtuBytes}
              onChange={(e) => setMtuBytes(Number(e.target.value) || 1500)}
            />
          </label>
          <button
            type="button"
            className="qs-btn primary"
            onClick={() => runAnalysis()}
            disabled={busy}
          >
            <Play size={13} />
            {busy ? "实测执行中..." : "执行 C++20 握手基准"}
          </button>
        </div>
      </div>

      {error && <div className="qs-banner critical">{error}</div>}

      {result && (
        <>
          <TlsHandshakeBarChart
            profiles={result.profiles}
            mtuBytes={result.mtu_bytes}
          />

          <div className="qs-table-wrap">
            <table className="qs-table">
              <thead>
                <tr>
                  <th>握手方案</th>
                  <th>密钥协商 / 签名</th>
                  <th>抗量子属性</th>
                  <th>ClientHello / ServerHello / 证书链</th>
                  <th>总握手载荷</th>
                  <th>TCP 分片 / MTU 风险</th>
                  <th>密码总耗时</th>
                </tr>
              </thead>
              <tbody>
                {result.profiles.map((p) => (
                  <tr key={p.id}>
                    <td style={{ fontWeight: 600 }}>{p.name}</td>
                    <td className="qs-mono" style={{ fontSize: 11 }}>
                      {p.kex_algorithm} + {p.sig_algorithm}
                    </td>
                    <td>
                      <span
                        className={`qs-pill ${p.quantum_safe ? "safe" : "critical"}`}
                      >
                        {p.quantum_safe ? "抗量子" : "易受 Shor 破译"}
                      </span>
                    </td>
                    <td className="qs-mono" style={{ fontSize: 11 }}>
                      {p.client_hello_bytes} / {p.server_hello_bytes} / {p.cert_chain_bytes} B
                    </td>
                    <td className="qs-mono" style={{ fontWeight: 600 }}>
                      {p.total_handshake_bytes.toLocaleString()} B ({p.overhead_ratio_vs_classical.toFixed(2)}x)
                    </td>
                    <td>
                      <span className="qs-mono">{p.tcp_packets_needed} 包</span>{" "}
                      <span className="qs-pill medium">{p.mtu_fragmentation_risk}</span>
                    </td>
                    <td className="qs-mono" style={{ color: "var(--accent)", fontWeight: 600 }}>
                      {p.steps_us.total_crypto_us.toFixed(1)} μs
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="qs-row" style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
            <ShieldCheck size={14} style={{ color: "var(--accent)" }} />
            <span>
              执行模式: {result.native_cpp20 ? "C++20 原生 AVX2+OpenMP 密码内核" : "兼容模式"} | 采样 {result.iterations} 轮平均微秒耗时
            </span>
          </div>
        </>
      )}
    </section>
  );
};
