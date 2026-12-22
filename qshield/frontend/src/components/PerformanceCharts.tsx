import React from "react";
import type {
  BenchmarkEngineResult,
  TlsHandshakeProfile,
} from "../types/qshield";

export const TlsHandshakeBarChart: React.FC<{
  profiles: TlsHandshakeProfile[];
  mtuBytes: number;
}> = ({ profiles, mtuBytes }) => {
  const maxBytes = Math.max(
    mtuBytes * 1.5,
    ...profiles.map((p) => p.total_handshake_bytes)
  );
  const maxUs = Math.max(
    100,
    ...profiles.map((p) => p.steps_us.total_crypto_us)
  );

  return (
    <div className="qs-grid-2">
      <div className="qs-card-elevated qs-col" style={{ gap: 10 }}>
        <div className="qs-between">
          <span className="qs-label" style={{ color: "var(--text-primary)" }}>
            握手字节开销对比 (Bytes vs MTU {mtuBytes}B)
          </span>
          <span
            className="qs-mono"
            style={{ fontSize: 11, color: "var(--text-muted)" }}
          >
            ClientHello / ServerHello / CertChain
          </span>
        </div>
        {profiles.map((p) => {
          const chW = (p.client_hello_bytes / maxBytes) * 100;
          const shW = (p.server_hello_bytes / maxBytes) * 100;
          const ccW = (p.cert_chain_bytes / maxBytes) * 100;
          return (
            <div key={p.id} className="qs-col" style={{ gap: 4 }}>
              <div className="qs-between" style={{ fontSize: 11.5 }}>
                <span style={{ fontWeight: 550 }}>{p.name}</span>
                <span className="qs-mono">
                  {p.total_handshake_bytes.toLocaleString()} B (
                  {p.overhead_ratio_vs_classical.toFixed(2)}x)
                </span>
              </div>
              <div
                style={{
                  display: "flex",
                  height: 12,
                  borderRadius: 4,
                  overflow: "hidden",
                  background: "var(--bg-inset)",
                  border: "1px solid var(--border-hairline)",
                }}
              >
                <div
                  style={{ width: `${chW}%`, background: "var(--risk-medium)" }}
                  title={`ClientHello: ${p.client_hello_bytes} B`}
                />
                <div
                  style={{ width: `${shW}%`, background: "var(--accent)" }}
                  title={`ServerHello: ${p.server_hello_bytes} B`}
                />
                <div
                  style={{ width: `${ccW}%`, background: "var(--risk-high)" }}
                  title={`CertChain: ${p.cert_chain_bytes} B`}
                />
              </div>
            </div>
          );
        })}
      </div>

      <div className="qs-card-elevated qs-col" style={{ gap: 10 }}>
        <div className="qs-between">
          <span className="qs-label" style={{ color: "var(--text-primary)" }}>
            C++20 握手密码计算延迟 (μs)
          </span>
          <span
            className="qs-mono"
            style={{ fontSize: 11, color: "var(--text-muted)" }}
          >
            KeyGen / Encaps / Sign / Decaps / Verify
          </span>
        </div>
        {profiles.map((p) => {
          const pct = Math.min(100, (p.steps_us.total_crypto_us / maxUs) * 100);
          return (
            <div key={p.id} className="qs-col" style={{ gap: 4 }}>
              <div className="qs-between" style={{ fontSize: 11.5 }}>
                <span style={{ fontWeight: 550 }}>{p.name}</span>
                <span className="qs-mono">
                  {p.steps_us.total_crypto_us.toFixed(1)} μs
                </span>
              </div>
              <div className="qs-progress-track" style={{ height: 11 }}>
                <div
                  className="qs-progress-fill"
                  style={{
                    width: `${Math.max(4, pct)}%`,
                    background: p.quantum_safe
                      ? "var(--accent)"
                      : "var(--risk-medium)",
                  }}
                />
              </div>
              <div
                className="qs-mono"
                style={{ fontSize: 10.5, color: "var(--text-muted)" }}
              >
                KG {p.steps_us.client_keygen_us.toFixed(1)} / Enc{" "}
                {p.steps_us.server_encaps_us.toFixed(1)} / Sign{" "}
                {p.steps_us.server_sign_us.toFixed(1)} / Dec{" "}
                {p.steps_us.client_decaps_us.toFixed(1)} / Ver{" "}
                {p.steps_us.client_verify_us.toFixed(1)} μs
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export const BenchmarkBarsSvg: React.FC<{
  results: BenchmarkEngineResult[];
}> = ({ results }) => {
  const maxLogOps = Math.max(
    1,
    ...results.map((r) => Math.log10(Math.max(10, r.ops_per_sec)))
  );
  const maxBytes = Math.max(
    256,
    ...results.map((r) => r.pk_bytes + r.ct_or_sig_bytes)
  );

  return (
    <div className="qs-grid-2">
      <div className="qs-card-elevated qs-col" style={{ gap: 8 }}>
        <div className="qs-between">
          <span className="qs-label" style={{ color: "var(--text-primary)" }}>
            AVX2+OpenMP 吞吐量 (ops/s, 对数刻度)
          </span>
        </div>
        {results.map((r) => {
          const pct =
            (Math.log10(Math.max(10, r.ops_per_sec)) / maxLogOps) * 100;
          return (
            <div key={r.algorithm} className="qs-col" style={{ gap: 3 }}>
              <div className="qs-between" style={{ fontSize: 11.5 }}>
                <span className="qs-mono" style={{ fontWeight: 600 }}>
                  {r.algorithm}
                </span>
                <span className="qs-mono" style={{ color: "var(--accent)" }}>
                  {Math.round(r.ops_per_sec).toLocaleString()} ops/s
                </span>
              </div>
              <div className="qs-progress-track">
                <div
                  className="qs-progress-fill"
                  style={{
                    width: `${Math.max(8, pct)}%`,
                    background: "var(--accent)",
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>

      <div className="qs-card-elevated qs-col" style={{ gap: 8 }}>
        <div className="qs-between">
          <span className="qs-label" style={{ color: "var(--text-primary)" }}>
            公钥 + 密文/签名总字节载荷 (Bytes)
          </span>
        </div>
        {results.map((r) => {
          const total = r.pk_bytes + r.ct_or_sig_bytes;
          const pct = Math.min(100, (total / maxBytes) * 100);
          return (
            <div key={r.algorithm} className="qs-col" style={{ gap: 3 }}>
              <div className="qs-between" style={{ fontSize: 11.5 }}>
                <span className="qs-mono" style={{ fontWeight: 600 }}>
                  {r.algorithm}
                </span>
                <span
                  className="qs-mono"
                  style={{ color: "var(--text-secondary)" }}
                >
                  PK {r.pk_bytes} B + Payload {r.ct_or_sig_bytes} B
                </span>
              </div>
              <div className="qs-progress-track">
                <div
                  className="qs-progress-fill"
                  style={{
                    width: `${Math.max(5, pct)}%`,
                    background: "var(--risk-medium)",
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
