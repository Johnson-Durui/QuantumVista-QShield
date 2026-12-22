import React, { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Cpu,
  Gauge,
  Play,
  ShieldAlert,
  Terminal,
} from "lucide-react";
import { qshieldApi } from "../api/client";
import { CopyCodeBlock } from "../components/DiffCodeBlock";
import {
  BenchmarkBarsSvg,
  riskLabelZh,
  riskPillClass,
} from "../components/VisualCharts";
import type {
  BenchmarkSuiteResponse,
  SystemDoctorResponse,
  ThreatMatrixEntry,
} from "../types/qshield";
import {
  CLI_USAGE_SNIPPET,
  CURL_REST_SNIPPET,
  PYTHON_SDK_SNIPPET,
} from "./sdkTemplates";

type SdkTab = "python" | "curl" | "cli";

interface DiagnosticsWorkspaceProps {
  doctor: SystemDoctorResponse | null;
  onRefreshDoctor: () => void;
}

function formatQubits(n: number): string {
  if (n <= 0) return "不可行";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

function formatHours(h: number): string {
  if (h <= 0) return "宇宙年龄级";
  if (h >= 8760) return `${(h / 8760).toFixed(1)} 年`;
  if (h >= 24) return `${(h / 24).toFixed(1)} 天`;
  return `${h.toFixed(1)} 小时`;
}

export const DiagnosticsWorkspace: React.FC<DiagnosticsWorkspaceProps> = ({
  doctor,
  onRefreshDoctor,
}) => {
  const [bench, setBench] = useState<BenchmarkSuiteResponse | null>(null);
  const [benchIterations, setBenchIterations] = useState(25);
  const [includeSlh, setIncludeSlh] = useState(true);
  const [benchBusy, setBenchBusy] = useState(false);

  const [threatMatrix, setThreatMatrix] = useState<ThreatMatrixEntry[]>([]);
  const [familyFilter, setFamilyFilter] = useState("ALL");
  const [sdkTab, setSdkTab] = useState<SdkTab>("python");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await qshieldApi.assessCompliance({
          data_shelf_life_years: 7,
          migration_years: 3,
          crqc_horizon_years: 8,
        });
        if (active) setThreatMatrix(res.threat_matrix || []);
      } catch {
        // ignore
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const handleRunBench = async () => {
    setBenchBusy(true);
    setError(null);
    try {
      const res = await qshieldApi.runPqcBenchmarks({
        iterations: benchIterations,
        include_slh_dsa: includeSlh,
      });
      setBench(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "C++20 吞吐基准运行失败");
    } finally {
      setBenchBusy(false);
    }
  };

  const filteredThreats = useMemo(() => {
    if (familyFilter === "ALL") return threatMatrix;
    return threatMatrix.filter((t) => {
      const fam = (t.family || "").toUpperCase();
      if (familyFilter === "ASYMMETRIC") {
        return fam.includes("RSA") || fam.includes("ECC") || fam.includes("ASYM");
      }
      if (familyFilter === "SYMMETRIC") {
        return fam.includes("SYM") || fam.includes("HASH");
      }
      return fam.includes("PQC") || fam.includes("LATTICE") || t.risk_level === "SAFE";
    });
  }, [threatMatrix, familyFilter]);

  const engines = doctor?.native_core?.engines || [];
  const kats = doctor?.kat_self_tests || [];

  return (
    <div className="qs-container">
      <div className="qs-page-head">
        <div>
          <h1 className="qs-page-title">C++20 密码内核、威胁估算与 SDK</h1>
          <p className="qs-page-desc">
            7/7 零依赖 C++20 抗量子引擎健康矩阵 (含 secp256k1 / BIP-340 比特币引擎)、NIST/RFC/BIP KAT 向量自检、AVX2+OpenMP 吞吐基准与 Shor/Grover 量子破译估算
          </p>
        </div>
        <div className="qs-row">
          <button type="button" className="qs-btn" onClick={onRefreshDoctor}>
            <Cpu size={13} />
            重新自检内核
          </button>
          <button
            type="button"
            className="qs-btn primary"
            onClick={handleRunBench}
            disabled={benchBusy}
          >
            <Play size={13} />
            {benchBusy ? "基准压测中..." : "运行 AVX2+OpenMP 吞吐基准"}
          </button>
        </div>
      </div>

      {error && (
        <div className="qs-banner critical">
          <ShieldAlert size={15} style={{ flexShrink: 0 }} />
          <span>{error}</span>
        </div>
      )}

      {/* 7/7 Native Engine Matrix + KAT Self-Test Badges */}
      <section className="qs-card">
        <div className="qs-card-head">
          <div className="qs-col" style={{ gap: 2 }}>
            <span className="qs-card-title">
              <Cpu size={15} style={{ color: "var(--accent)" }} />
              C++20 密码引擎健康矩阵 ({doctor?.native_core?.engines_ready ?? 0}/
              {doctor?.native_core?.engines_total ?? 7})
            </span>
            <span className="qs-card-subtitle qs-mono">
              版本 {doctor?.native_core?.version || "2.0.0"} | AVX2:{" "}
              {doctor?.native_core?.avx2 ? "启用" : "否"} | FMA:{" "}
              {doctor?.native_core?.fma ? "启用" : "否"} | OpenMP:{" "}
              {doctor?.native_core?.openmp ? `${doctor.native_core.threads} 线程` : "关闭"}
            </span>
          </div>
          <div className="qs-row">
            {kats.map((k) => (
              <span
                key={k.name}
                className={`qs-pill ${k.passed ? "safe" : "critical"}`}
                title={k.detail}
              >
                <CheckCircle2 size={11} />
                {k.name}
              </span>
            ))}
          </div>
        </div>

        <div className="qs-kpi-grid-3">
          {engines.map((eng) => (
            <div key={eng.id} className="qs-card-elevated qs-col" style={{ gap: 6 }}>
              <div className="qs-between">
                <span style={{ fontWeight: 600, fontSize: 12.5 }}>{eng.name}</span>
                <span className={`qs-pill ${eng.ready && eng.self_test_passed ? "safe" : "high"}`}>
                  {eng.ready ? "就绪" : "降级"}
                </span>
              </div>
              <div className="qs-mono" style={{ fontSize: 11, color: "var(--accent)" }}>
                {eng.standard}
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
                {eng.detail}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Live AVX2+OpenMP Throughput Benchmark */}
      <section className="qs-card">
        <div className="qs-card-head">
          <span className="qs-card-title">
            <Gauge size={15} style={{ color: "var(--teal)" }} />
            实时 AVX2+OpenMP 吞吐基准与字节开销对比
          </span>
          <div className="qs-row">
            <label className="qs-row" style={{ gap: 6, fontSize: 11.5 }}>
              <span style={{ color: "var(--text-secondary)" }}>迭代次数</span>
              <input
                type="number"
                className="qs-input qs-mono"
                style={{ width: 72 }}
                min={10}
                max={200}
                value={benchIterations}
                onChange={(e) => setBenchIterations(Math.max(10, Number(e.target.value) || 25))}
              />
            </label>
            <label className="qs-row" style={{ gap: 6, fontSize: 11.5, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={includeSlh}
                onChange={(e) => setIncludeSlh(e.target.checked)}
              />
              <span>包含 SLH-DSA</span>
            </label>
            <button
              type="button"
              className="qs-btn primary sm"
              onClick={handleRunBench}
              disabled={benchBusy}
            >
              <Play size={12} />
              {benchBusy ? "执行中..." : "立即压测"}
            </button>
          </div>
        </div>

        {!bench ? (
          <div
            className="qs-card-elevated"
            style={{ color: "var(--text-muted)", fontSize: 12 }}
          >
            点击「运行 AVX2+OpenMP 吞吐基准」实时调用 C++20 密码内核测算 ML-KEM-512/768/1024、ML-DSA-44/65/87、SLH-DSA 与混合信封的 ops/s 与微秒延迟。
          </div>
        ) : (
          <div className="qs-col" style={{ gap: 12 }}>
            <div className="qs-mono" style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
              引擎 {bench.engine_version} | 指令集 {bench.simd_isa} | 线程数 {bench.threads} | 基准总耗时 {bench.total_elapsed_ms.toFixed(1)} ms
            </div>

            <BenchmarkBarsSvg results={bench.results} />

            <div className="qs-table-wrap">
              <table className="qs-table">
                <thead>
                  <tr>
                    <th>算法</th>
                    <th>NIST 等级</th>
                    <th>KeyGen (μs)</th>
                    <th>核心操作 1 (μs)</th>
                    <th>核心操作 2 (μs)</th>
                    <th>吞吐量 (ops/s)</th>
                    <th>公钥 / 私钥 / 载荷 (Bytes)</th>
                  </tr>
                </thead>
                <tbody>
                  {bench.results.map((r) => (
                    <tr key={r.algorithm}>
                      <td className="qs-mono" style={{ fontWeight: 600 }}>
                        {r.algorithm}
                      </td>
                      <td className="qs-mono">L{r.nist_level}</td>
                      <td className="qs-mono">{r.keygen_us.toFixed(1)}</td>
                      <td className="qs-mono">
                        {r.op1_name}: {r.op1_us.toFixed(1)}
                      </td>
                      <td className="qs-mono">
                        {r.op2_name}: {r.op2_us.toFixed(1)}
                      </td>
                      <td className="qs-mono" style={{ color: "var(--accent)", fontWeight: 600 }}>
                        {Math.round(r.ops_per_sec).toLocaleString()}
                      </td>
                      <td className="qs-mono">
                        {r.pk_bytes} / {r.sk_bytes} / {r.ct_or_sig_bytes}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      {/* Full-Width Shor / Grover Threat Cost Estimator */}
      <section className="qs-card">
        <div className="qs-card-head">
          <span className="qs-card-title">
            Shor / Grover 量子破译资源估算矩阵
          </span>
          <div className="qs-tabs">
            {(
              [
                ["ALL", "全部"],
                ["ASYMMETRIC", "非对称 (RSA/ECC)"],
                ["SYMMETRIC", "对称/哈希"],
                ["PQC", "抗量子 PQC"],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                className={`qs-tab ${familyFilter === k ? "active" : ""}`}
                onClick={() => setFamilyFilter(k)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="qs-table-wrap">
          <table className="qs-table">
            <thead>
              <tr>
                <th>算法</th>
                <th>量子攻击向量</th>
                <th>经典 / 抗量子安全位</th>
                <th>逻辑 / 物理比特需求</th>
                <th>预估破译耗时</th>
                <th>风险 / 替代建议</th>
              </tr>
            </thead>
            <tbody>
              {filteredThreats.map((t) => (
                <tr key={t.algorithm}>
                  <td className="qs-mono" style={{ fontWeight: 600 }}>
                    {t.algorithm}
                  </td>
                  <td className="qs-mono" style={{ fontSize: 11 }}>
                    {t.quantum_attack}
                  </td>
                  <td className="qs-mono">
                    {t.classical_bits} / {t.post_quantum_bits} bit
                  </td>
                  <td className="qs-mono">
                    {formatQubits(t.logical_qubits)} / {formatQubits(t.physical_qubits)}
                  </td>
                  <td className="qs-mono">{formatHours(t.estimated_break_hours)}</td>
                  <td>
                    <span className={`qs-pill ${riskPillClass(t.risk_level)}`}>
                      {riskLabelZh(t.risk_level)}
                    </span>{" "}
                    <span className="qs-mono" style={{ fontSize: 11, color: "var(--text-secondary)" }}>
                      {t.replacement}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Full-Width SDK & CLI Codegen */}
      <section className="qs-card">
        <div className="qs-card-head">
          <span className="qs-card-title">
            <Terminal size={15} style={{ color: "var(--accent)" }} />
            SDK 与 CLI 集成代码生成器
          </span>
          <div className="qs-tabs">
            <button
              type="button"
              className={`qs-tab ${sdkTab === "python" ? "active" : ""}`}
              onClick={() => setSdkTab("python")}
            >
              Python SDK
            </button>
            <button
              type="button"
              className={`qs-tab ${sdkTab === "curl" ? "active" : ""}`}
              onClick={() => setSdkTab("curl")}
            >
              cURL REST
            </button>
            <button
              type="button"
              className={`qs-tab ${sdkTab === "cli" ? "active" : ""}`}
              onClick={() => setSdkTab("cli")}
            >
              qshield CLI
            </button>
          </div>
        </div>

        <CopyCodeBlock
          title={
            sdkTab === "python"
              ? "Python httpx 集成示例 (CBOM 扫描 + 混合信封加解密)"
              : sdkTab === "curl"
                ? "cURL REST API 快速调用示例"
                : "qshield 命令行工具常用指令"
          }
          code={
            sdkTab === "python"
              ? PYTHON_SDK_SNIPPET
              : sdkTab === "curl"
                ? CURL_REST_SNIPPET
                : CLI_USAGE_SNIPPET
          }
          maxHeight={340}
        />
      </section>
    </div>
  );
};
