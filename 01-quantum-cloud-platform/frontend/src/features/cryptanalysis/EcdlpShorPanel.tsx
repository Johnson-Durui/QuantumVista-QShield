import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, KeyRound, Play, ShieldAlert, XCircle } from "lucide-react";
import type { EcdlpShorResponse, ResultSource } from "../../types/cloud";
import { fetchEcdlpCurvePresets, runEcdlpShorAttack } from "../../engine/apiClient";
import {
  CURVE_PRESETS,
  CurveParams,
  CurvePreset,
  cyclicSubgroup,
  formatPoint,
  isOnCurve,
  isPrime,
  isSingular,
} from "../../engine/ellipticCurve";
import { KpiCard, StatusPill } from "../../components/ui/Primitives";
import {
  EllipticCurveLatticeSvg,
  QftInterferenceHeatmapSvg,
  RidgeConvention,
  fmtProb,
  ridgeHolds,
} from "./CryptanalysisCharts";

const CUSTOM = "custom";

export const EcdlpShorPanel: React.FC<{ onResult: (data: EcdlpShorResponse, source: ResultSource) => void }> = ({ onResult }) => {
  const def = CURVE_PRESETS[0];
  const [presetId, setPresetId] = useState<string>(def.id);
  const [p, setP] = useState(def.p);
  const [a, setA] = useState(def.a);
  const [b, setB] = useState(def.b);
  const [gx, setGx] = useState(def.gx);
  const [gy, setGy] = useState(def.gy);
  const [secretD, setSecretD] = useState(def.secret_d);
  const [m, setM] = useState(def.register_bits);
  const [noise, setNoise] = useState(0);
  const [shots, setShots] = useState(1024);
  const [showRidge, setShowRidge] = useState(true);

  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<EcdlpShorResponse | null>(null);
  const [source, setSource] = useState<ResultSource>("offline");
  const [presets, setPresets] = useState<CurvePreset[]>(CURVE_PRESETS);
  const reqSeq = useRef(0);

  // merge curated presets published by the live gateway (GET /api/v1/cryptanalysis/presets)
  useEffect(() => {
    let alive = true;
    fetchEcdlpCurvePresets().then((remote) => {
      if (!alive || remote.length === 0) return;
      setPresets((prev) => {
        const seen = new Set(prev.map((x) => `${x.p}|${x.a}|${x.b}|${x.gx}|${x.gy}`));
        const extra = remote.filter((x) => !seen.has(`${x.p}|${x.a}|${x.b}|${x.gx}|${x.gy}`) && !prev.some((y) => y.id === x.id));
        return extra.length ? [...prev, ...extra] : prev;
      });
    });
    return () => {
      alive = false;
    };
  }, []);

  const curve: CurveParams = { p, a, b };
  const localCheck = useMemo(() => {
    if (!isPrime(p)) return { ok: false, msg: `p = ${p} 不是素数` };
    if (p > 251) return { ok: false, msg: "教学仿真仅支持 p ≤ 251 的玩具素数域" };
    if (isSingular(curve)) return { ok: false, msg: `4a³ + 27b² ≡ 0 (mod ${p})：奇异曲线` };
    if (!isOnCurve(curve, { x: gx, y: gy })) return { ok: false, msg: `G = (${gx}, ${gy}) 不满足曲线方程` };
    return { ok: true, msg: "" };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p, a, b, gx, gy]);

  const subgroup = useMemo(
    () => (localCheck.ok ? cyclicSubgroup(curve, { x: gx, y: gy }) : [null]),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [localCheck.ok, p, a, b, gx, gy]
  );
  const r = subgroup.length;

  const run = useCallback(
    async (override?: Partial<{ secretD: number }>) => {
      const dVal = Math.min(Math.max(1, override?.secretD ?? secretD), Math.max(1, r - 1));
      if (!localCheck.ok) {
        setError(localCheck.msg);
        return;
      }
      const seq = ++reqSeq.current;
      setRunning(true);
      setError("");
      try {
        const out = await runEcdlpShorAttack({
          preset_id: null,
          p,
          a,
          b,
          gx,
          gy,
          secret_d: dVal,
          register_bits: m,
          noise_prob: noise,
          shots,
        });
        if (seq !== reqSeq.current) return;
        setResult(out.data);
        setSource(out.source);
        onResult(out.data, out.source);
      } catch (e) {
        if (seq === reqSeq.current) setError(e instanceof Error ? e.message : String(e));
      } finally {
        if (seq === reqSeq.current) setRunning(false);
      }
    },
    [localCheck, p, a, b, gx, gy, secretD, m, noise, shots, onResult, r]
  );

  // debounced live re-run on parameter change
  useEffect(() => {
    const tid = setTimeout(() => run(), 320);
    return () => clearTimeout(tid);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p, a, b, gx, gy, secretD, m, noise, shots]);

  const applyPreset = (id: string) => {
    setPresetId(id);
    const pre = presets.find((x) => x.id === id);
    if (!pre) return;
    setP(pre.p);
    setA(pre.a);
    setB(pre.b);
    setGx(pre.gx);
    setGy(pre.gy);
    setSecretD(pre.secret_d);
    setM(pre.register_bits);
  };

  const editCurve = (setter: (v: number) => void) => (e: React.ChangeEvent<HTMLInputElement>) => {
    setPresetId(CUSTOM);
    setter(Math.round(Number(e.target.value) || 0));
  };

  // pick the ridge convention that the returned peaks actually satisfy
  const convention: RidgeConvention = useMemo(() => {
    if (!result) return "k2_eq_dk1";
    const eq = (result.quantum_circuit.ridge_equation ?? "").replace(/\s+/g, "").toLowerCase();
    if (/^[jk]1\+d[*·]?[jk]2/.test(eq)) return "k1_plus_dk2";
    if (/^[jk]2(≡|=)d[*·]?[jk]1/.test(eq)) return "k2_eq_dk1";
    const M = result.qft2d_heatmap.length || 1 << result.quantum_circuit.register_bits_m;
    const rr = result.curve.subgroup_order_r || r;
    const top = result.top_peaks.slice(0, 8);
    const score = (c: RidgeConvention) => top.reduce((s, pk) => s + (ridgeHolds(c, pk.j1, pk.j2, result.secret_d, rr, M) ? pk.probability : 0), 0);
    return score("k1_plus_dk2") > score("k2_eq_dk1") ? "k1_plus_dk2" : "k2_eq_dk1";
  }, [result, r]);

  const preset = presets.find((x) => x.id === presetId);
  const rr = result?.curve.subgroup_order_r || r;
  const M = result ? result.qft2d_heatmap.length : 1 << m;
  const ridgeEq = convention === "k2_eq_dk1" ? "k₂ ≡ d·k₁ (mod r)" : "k₁ + d·k₂ ≡ 0 (mod r)";
  const engineRidge = result?.quantum_circuit.ridge_equation;
  const dMax = Math.max(1, r - 1);

  return (
    <section className="qv-card">
      <div className="qv-card-head">
        <div>
          <div className="qv-card-title">
            <KeyRound size={14} color="var(--accent-bright)" />
            <span>Panel A — Shor 椭圆曲线离散对数 (ECDLP) 精确量子态矢破译</span>
          </div>
          <div className="qv-card-subtitle">
            制备 Σ<sub>a,b</sub>|a,b⟩|aG + bQ⟩ → QFT<sup>†</sup><sub>2^m</sub> ⊗ QFT<sup>†</sup><sub>2^m</sub> → 测量 (j₁, j₂) → 经典后处理求解 d，并验证 d̂·G = Q
          </div>
        </div>
        <div className="qv-row" style={{ gap: 6 }}>
          {result && <StatusPill label={result.engine} tone="blue" />}
          <StatusPill label={source === "live" ? "C++20 网关实时" : "浏览器精确回退"} tone={source === "live" ? "emerald" : "amber"} dot />
          {result && <StatusPill label={`${result.elapsed_ms.toFixed(2)} ms`} />}
        </div>
      </div>

      <div className="qv-crypto-3col">
        {/* controls */}
        <div className="qv-card-elevated qv-crypto-controls">
          <label className="qv-field">
            <span>曲线预设</span>
            <select className="qv-select" value={presetId} onChange={(e) => applyPreset(e.target.value)}>
              {presets.map((pre) => (
                <option key={pre.id} value={pre.id}>{pre.label}</option>
              ))}
              <option value={CUSTOM}>自定义 y² ≡ x³ + ax + b (mod p)</option>
            </select>
          </label>
          {preset && <div className="qv-field-note">{preset.note}</div>}

          <div className="qv-field-row">
            <label className="qv-field"><span>p</span><input type="number" className="qv-input qv-mono" value={p} min={3} max={251} onChange={editCurve(setP)} /></label>
            <label className="qv-field"><span>a</span><input type="number" className="qv-input qv-mono" value={a} onChange={editCurve(setA)} /></label>
            <label className="qv-field"><span>b</span><input type="number" className="qv-input qv-mono" value={b} onChange={editCurve(setB)} /></label>
          </div>
          <div className="qv-field-row">
            <label className="qv-field"><span>G.x</span><input type="number" className="qv-input qv-mono" value={gx} onChange={editCurve(setGx)} /></label>
            <label className="qv-field"><span>G.y</span><input type="number" className="qv-input qv-mono" value={gy} onChange={editCurve(setGy)} /></label>
            <label className="qv-field"><span>shots</span><input type="number" className="qv-input qv-mono" value={shots} min={64} max={16384} step={64} onChange={(e) => setShots(Math.max(64, Math.min(16384, Math.round(Number(e.target.value) || 1024))))} /></label>
          </div>

          <label className="qv-field">
            <span className="qv-field-label-row">
              <span>私钥 d (1 ≤ d &lt; r = {r})</span>
              <span className="qv-mono" style={{ color: "var(--rose)" }}>d = {secretD}</span>
            </span>
            <input type="range" className="qv-range" min={1} max={dMax} step={1} value={Math.min(secretD, dMax)} onChange={(e) => setSecretD(Number(e.target.value))} />
          </label>

          <div className="qv-field">
            <span>计数寄存器位宽 m (共 2m 个控制比特 · {1 << m}×{1 << m})</span>
            <div className="qv-tabs" style={{ width: "fit-content" }}>
              {[3, 4, 5].map((v) => (
                <button key={v} type="button" className={`qv-tab ${m === v ? "active" : ""}`} title={`${1 << v}×${1 << v} 干涉矩阵`} onClick={() => setM(v)}>
                  m = {v}
                </button>
              ))}
            </div>
          </div>

          <label className="qv-field">
            <span className="qv-field-label-row">
              <span>退极化噪声 p</span>
              <span className="qv-mono" style={{ color: noise > 0 ? "var(--amber)" : "var(--text-secondary)" }}>{noise.toFixed(2)}</span>
            </span>
            <input type="range" className="qv-range" min={0} max={0.5} step={0.01} value={noise} onChange={(e) => setNoise(Number(e.target.value))} />
          </label>

          <label className="qv-check">
            <input type="checkbox" checked={showRidge} onChange={(e) => setShowRidge(e.target.checked)} />
            <span>叠加相长干涉脊线 <code className="qv-mono">{ridgeEq}</code></span>
          </label>

          {localCheck.ok && 1 << m < r && (
            <div className="qv-inline-alert">
              <ShieldAlert size={13} color="var(--amber)" />
              <span>2^m = {1 << m} &lt; r = {r}：计数寄存器频率分辨率不足，峰值无法唯一映射到 k ∈ Z_r，建议提高 m。</span>
            </div>
          )}

          {(error || !localCheck.ok) && (
            <div className="qv-inline-alert rose">
              <ShieldAlert size={13} />
              <span>{error || localCheck.msg}</span>
            </div>
          )}

          <button type="button" className="qv-btn primary" disabled={running || !localCheck.ok} onClick={() => run()}>
            <Play size={13} />
            <span>{running ? "态矢演化中..." : "执行 Shor ECDLP 破译"}</span>
          </button>
        </div>

        {/* lattice */}
        <div className="qv-crypto-chart">
          <div className="qv-chart-caption">
            <span>(i) E(F<sub>{p}</sub>) 有限域点阵 · #E = {result?.curve.group_order ?? "—"} · ⟨G⟩ 阶 r = {rr}</span>
            <span className="qv-mono" style={{ color: "var(--text-muted)" }}>点击 ⟨G⟩ 中任意点设为 Q</span>
          </div>
          {result ? (
            <EllipticCurveLatticeSvg
              p={result.curve.p}
              points={result.curve.curve_points}
              generator={result.curve.generator}
              publicKey={result.curve.public_key_Q}
              subgroup={result.curve.p === p ? subgroup : []}
              onPickMultiple={(k) => setSecretD(k)}
            />
          ) : (
            <div className="qv-chart-empty">正在枚举曲线点...</div>
          )}
        </div>

        {/* heatmap */}
        <div className="qv-crypto-chart">
          <div className="qv-chart-caption">
            <span>(ii) 2D 逆 QFT 干涉热图 P(j₁, j₂) · {M}×{M}</span>
            <span className="qv-mono" style={{ color: "var(--emerald)" }}>□ 脊线 {ridgeEq}</span>
          </div>
          {result ? (
            <QftInterferenceHeatmapSvg matrix={result.qft2d_heatmap} r={rr} d={result.secret_d} peaks={result.top_peaks} convention={convention} showRidge={showRidge} />
          ) : (
            <div className="qv-chart-empty">正在演化 2D 逆 QFT 态矢...</div>
          )}
        </div>
      </div>

      {/* (iii) peak table + verification */}
      {result && (
        <div className="qv-grid-main-side">
          <div className="qv-table-wrap" style={{ maxHeight: 300, overflowY: "auto" }}>
            <table className="qv-table compact">
              <thead>
                <tr>
                  <th>#</th>
                  <th>(j₁, j₂)</th>
                  <th>k = round(r·j / 2^m)</th>
                  <th>测量概率</th>
                  <th>候选私钥 d̂</th>
                  <th>d̂·G = Q ?</th>
                </tr>
              </thead>
              <tbody>
                {result.top_peaks.map((pk, i) => (
                  <tr key={`${pk.j1}-${pk.j2}`}>
                    <td className="qv-mono" style={{ color: "var(--text-muted)" }}>{i + 1}</td>
                    <td className="qv-mono">({pk.j1}, {pk.j2})</td>
                    <td className="qv-mono" style={{ color: "var(--text-secondary)" }}>
                      ({pk.k1_mod_r ?? Math.round((rr * pk.j1) / M) % rr}, {pk.k2_mod_r ?? Math.round((rr * pk.j2) / M) % rr})
                    </td>
                    <td className="qv-mono">
                      <span className="qv-prob-bar">
                        <span style={{ width: `${Math.min(100, (pk.probability / Math.max(1e-12, result.top_peaks[0]?.probability ?? 1)) * 100)}%` }} />
                      </span>
                      {fmtProb(pk.probability, 2)}
                    </td>
                    <td className="qv-mono" style={{ fontWeight: 600 }}>{pk.candidate_d ?? "— (不可逆)"}</td>
                    <td>
                      <StatusPill label={pk.valid_key ? "命中" : "无效"} tone={pk.valid_key ? "emerald" : "rose"} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className={`qv-verify-card ${result.verified ? "ok" : "fail"}`}>
            <div className="qv-row" style={{ justifyContent: "space-between" }}>
              <div className="qv-card-title">
                {result.verified ? <CheckCircle2 size={15} color="var(--emerald)" /> : <XCircle size={15} color="var(--rose)" />}
                <span>(iii) 私钥恢复验证</span>
              </div>
              <StatusPill label={result.verified ? "d_recovered == secret_d" : "恢复失败 / 需重复测量"} tone={result.verified ? "emerald" : "rose"} dot />
            </div>
            <div className="qv-verify-equation qv-mono">
              <span>d̂ = <b style={{ color: result.verified ? "var(--emerald)" : "var(--rose)" }}>{result.recovered_d ?? "—"}</b></span>
              <span style={{ color: "var(--text-muted)" }}>{result.verified ? "==" : "≠"}</span>
              <span>d = <b style={{ color: "var(--rose)" }}>{result.secret_d}</b></span>
            </div>
            <div className="qv-kpi-grid-2">
              <KpiCard label="量子单次成功概率" value={fmtProb(result.success_probability, 1)} sub="有效峰概率质量总和" tone="emerald" inset />
              <KpiCard label="C++20 演化延迟" value={`${result.elapsed_ms.toFixed(2)} ms`} sub={source === "live" ? "OpenMP / AVX2" : "浏览器回退"} tone="blue" inset />
              <KpiCard label="线路规模" value={`${result.quantum_circuit.total_qubits} Q`} sub={`2m = ${2 * result.quantum_circuit.register_bits_m} 计数 + 点寄存器`} inset />
              <KpiCard label="期望重复次数" value={result.success_probability > 0 ? `${(1 / result.success_probability).toFixed(1)}×` : "∞"} sub="1 / P_success" inset />
            </div>
            <div className="qv-verify-meta qv-mono">
              <span>{result.curve.equation}</span>
              <span>G = {formatPoint(result.curve.generator)} · Q = dG = {formatPoint(result.curve.public_key_Q)}</span>
              <span>r = {rr} · {rr > 0 && (M % rr === 0 ? "r | 2^m 精确脊线" : "r ∤ 2^m 取整近似")} · 噪声 p = {result.quantum_circuit.noise_prob.toFixed(2)}</span>
              {engineRidge && <span>引擎脊线方程: {engineRidge} (k = round(r·j / 2^m) mod r)</span>}
            </div>
          </div>
        </div>
      )}
    </section>
  );
};
