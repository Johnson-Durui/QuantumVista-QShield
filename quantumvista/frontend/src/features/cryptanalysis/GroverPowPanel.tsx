import React, { useCallback, useEffect, useRef, useState } from "react";
import { Hash, Play, RefreshCw, ShieldAlert } from "lucide-react";
import type { GroverPowResponse, ResultSource } from "../../types/cloud";
import { runGroverPowSearch } from "../../engine/apiClient";
import { KpiCard, StatusPill } from "../../components/ui/Primitives";
import { GroverOscillationSvg, fmtCount, fmtProb } from "./CryptanalysisCharts";

export const GroverPowPanel: React.FC<{ onResult: (data: GroverPowResponse, source: ResultSource) => void }> = ({ onResult }) => {
  const [nQubits, setNQubits] = useState(12);
  const [zeros, setZeros] = useState(8);
  const [seed, setSeed] = useState(20261209);
  const [maxIter, setMaxIter] = useState(28);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<GroverPowResponse | null>(null);
  const [source, setSource] = useState<ResultSource>("offline");
  const seq = useRef(0);

  const run = useCallback(async () => {
    const id = ++seq.current;
    setRunning(true);
    setError("");
    try {
      const out = await runGroverPowSearch({
        n_qubits: nQubits,
        difficulty_zero_bits: Math.min(zeros, nQubits),
        header_seed: seed,
        max_iterations: maxIter,
      });
      if (id !== seq.current) return;
      setResult(out.data);
      setSource(out.source);
      onResult(out.data, out.source);
    } catch (e) {
      if (id === seq.current) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (id === seq.current) setRunning(false);
    }
  }, [nQubits, zeros, seed, maxIter, onResult]);

  useEffect(() => {
    const tid = setTimeout(() => run(), 300);
    return () => clearTimeout(tid);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nQubits, zeros, seed, maxIter]);

  const N = result?.search_space_N ?? 2 ** nQubits;
  const Mk = result?.matching_solutions_M ?? 0;
  const theoretical = Mk > 0 ? Math.floor((Math.PI / 4) * Math.sqrt(N / Mk)) : 0;

  return (
    <section className="qv-card">
      <div className="qv-card-head">
        <div>
          <div className="qv-card-title">
            <Hash size={14} color="var(--accent-bright)" />
            <span>Panel B — Grover 比特币 PoW 哈希前像振幅放大</span>
          </div>
          <div className="qv-card-subtitle">
            Oracle 标记 H(nonce ⊕ seed) 前导零 ≥ d<sub>zeros</sub> 的 nonce (模拟 SHA256d(header‖nonce) &lt; Target)，迭代 (2|s⟩⟨s| − I)·O<sub>f</sub>；仅二次加速 O(√(N/M))
          </div>
        </div>
        <div className="qv-row" style={{ gap: 6 }}>
          {result && <StatusPill label={result.engine} tone="blue" />}
          <StatusPill label={source === "live" ? "C++20 网关实时" : "浏览器精确回退"} tone={source === "live" ? "emerald" : "amber"} dot />
          {result && <StatusPill label={`${result.elapsed_ms.toFixed(2)} ms`} />}
        </div>
      </div>

      <div className="qv-grid-side-main">
        <div className="qv-card-elevated qv-crypto-controls">
          <label className="qv-field">
            <span className="qv-field-label-row">
              <span>搜索比特数 n (N = 2^n)</span>
              <span className="qv-mono">n = {nQubits} · N = {fmtCount(2 ** nQubits)}</span>
            </span>
            <input type="range" className="qv-range" min={4} max={16} step={1} value={nQubits} onChange={(e) => setNQubits(Number(e.target.value))} />
          </label>
          <label className="qv-field">
            <span className="qv-field-label-row">
              <span>难度：前导零比特 d_zeros</span>
              <span className="qv-mono" style={{ color: "var(--amber)" }}>{Math.min(zeros, nQubits)} bits · 期望 M ≈ {fmtCount(2 ** nQubits / 2 ** Math.min(zeros, nQubits))}</span>
            </span>
            <input type="range" className="qv-range" min={1} max={nQubits} step={1} value={Math.min(zeros, nQubits)} onChange={(e) => setZeros(Number(e.target.value))} />
          </label>
          <label className="qv-field">
            <span className="qv-field-label-row">
              <span>最大迭代 K_max</span>
              <span className="qv-mono">{maxIter}</span>
            </span>
            <input type="range" className="qv-range" min={4} max={128} step={1} value={maxIter} onChange={(e) => setMaxIter(Number(e.target.value))} />
          </label>
          <div className="qv-field">
            <span>区块头种子 header_seed</span>
            <div className="qv-row" style={{ gap: 6, flexWrap: "nowrap" }}>
              <input type="number" className="qv-input qv-mono" style={{ flex: 1, minWidth: 0 }} value={seed} onChange={(e) => setSeed(Math.max(0, Math.round(Number(e.target.value) || 0)))} />
              <button type="button" className="qv-btn sm" title="随机新区块头" onClick={() => setSeed(Math.floor(Math.random() * 2 ** 31))}>
                <RefreshCw size={12} />
              </button>
            </div>
          </div>
          <div className="qv-field-note">
            理论最优 k* = ⌊π/4·√(N/M)⌋ = <b className="qv-mono">{theoretical}</b>；超过 k* 后振幅越过目标子空间产生过旋转衰减。真实比特币 PoW 难度 ~2^78 次哈希，Grover 仅降至 ~2^39 次串行 Oracle 调用且无法并行摊销，因此 PoW 并非主要量子威胁。
          </div>
          {error && (
            <div className="qv-inline-alert rose">
              <ShieldAlert size={13} />
              <span>{error}</span>
            </div>
          )}
          <button type="button" className="qv-btn primary" disabled={running} onClick={() => run()}>
            <Play size={13} />
            <span>{running ? "振幅放大中..." : "运行 Grover PoW 搜索"}</span>
          </button>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
          <div className="qv-kpi-grid-3">
            <KpiCard label="搜索空间 N / 解数 M" value={result ? `${fmtCount(result.search_space_N)} / ${result.matching_solutions_M}` : "—"} sub={result ? `M/N = ${fmtProb(result.classical_single_try_prob, 3)}` : undefined} inset />
            <KpiCard label="最优迭代 k*" value={result ? `${result.optimal_iterations}` : "—"} sub={`经典期望 ≈ ${result && result.matching_solutions_M > 0 ? fmtCount(result.search_space_N / result.matching_solutions_M) : "—"} 次`} tone="emerald" inset />
            <KpiCard label="量子峰值命中率" value={result ? fmtProb(result.quantum_peak_prob, 2) : "—"} sub={result ? `二次加速 ×${result.quadratic_speedup_factor.toFixed(2)}` : undefined} tone="blue" inset />
          </div>
          {result ? (
            <GroverOscillationSvg trajectory={result.trajectory} optimal={result.optimal_iterations} classicalSingle={result.classical_single_try_prob} />
          ) : (
            <div className="qv-chart-empty" style={{ height: 280 }}>正在演化 Grover 态矢...</div>
          )}
        </div>
      </div>

      {result && result.winning_nonces.length > 0 && (
        <div className="qv-table-wrap" style={{ maxHeight: 260, overflowY: "auto" }}>
          <table className="qv-table compact">
            <thead>
              <tr>
                <th>#</th>
                <th>获胜 nonce</th>
                <th>十六进制</th>
                <th>H(nonce ⊕ seed) 摘要比特 (前导零高亮)</th>
                <th>k* 处测量概率</th>
              </tr>
            </thead>
            <tbody>
              {result.winning_nonces.map((w, i) => {
                const lz = w.digest_bits.match(/^0*/)?.[0].length ?? 0;
                return (
                  <tr key={`${w.nonce}-${i}`}>
                    <td className="qv-mono" style={{ color: "var(--text-muted)" }}>{i + 1}</td>
                    <td className="qv-mono">{w.nonce}</td>
                    <td className="qv-mono" style={{ color: "var(--accent-bright)" }}>{w.nonce_hex}</td>
                    <td className="qv-mono" style={{ fontSize: 11 }}>
                      <span style={{ color: "var(--emerald)", fontWeight: 700 }}>{w.digest_bits.slice(0, lz)}</span>
                      <span style={{ color: "var(--text-secondary)" }}>{w.digest_bits.slice(lz, 32)}</span>
                      {w.digest_bits.length > 32 && <span style={{ color: "var(--text-muted)" }}>…</span>}
                    </td>
                    <td className="qv-mono">{fmtProb(w.probability, 3)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
