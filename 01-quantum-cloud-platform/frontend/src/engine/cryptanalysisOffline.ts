/**
 * QuantumVista Studio v9.0 — in-browser exact fallback for the cryptanalysis workspace.
 *
 * Loaded lazily (dynamic import) only when the FastAPI / C++20 gateway is unreachable.
 *  - Shor ECDLP: exact amplitude evaluation of (QFT_M^† ⊗ QFT_M^†) Σ_{a,b} |a,b⟩|aG + bQ⟩,
 *    marginalised over the point register, plus a depolarising mix p·I/M².
 *  - Grover PoW: exact 2-subspace statevector evolution (equal to the full 2^n statevector by symmetry)
 *    with a bijective ARX micro-hash oracle.
 *  - FTQC: transparent analytic surface-code / qLDPC resource model (clearly labelled as a model).
 */
import type {
  EcdlpShorPeak,
  EcdlpShorRequest,
  EcdlpShorResponse,
  FtqcArchitectureEstimate,
  FtqcBitcoinRequest,
  FtqcBitcoinResponse,
  FtqcTargetComparison,
  FtqcTimelinePoint,
  GroverPowRequest,
  GroverPowResponse,
} from "../types/cloud";
import {
  AffinePoint,
  CurveParams,
  cyclicSubgroup,
  ecMul,
  enumerateCurvePoints,
  gcd,
  isOnCurve,
  isSingular,
  modInv,
  pointEq,
} from "./ellipticCurve";

const now = () => (typeof performance !== "undefined" ? performance.now() : Date.now());

// ---------------------------------------------------------------- Shor ECDLP
export function simulateEcdlpShor(req: EcdlpShorRequest): EcdlpShorResponse {
  const t0 = now();
  const curve: CurveParams = { p: req.p, a: req.a, b: req.b };
  if (req.p < 3 || req.p > 251) throw new Error("离线模式仅支持 3 ≤ p ≤ 251 的小素数域");
  if (isSingular(curve)) throw new Error(`曲线奇异：4a³ + 27b² ≡ 0 (mod ${req.p})，不构成椭圆曲线群`);
  const G: AffinePoint = { x: req.gx, y: req.gy };
  if (!isOnCurve(curve, G)) throw new Error(`生成元 G = (${req.gx}, ${req.gy}) 不在曲线上`);
  const m = Math.max(2, Math.min(5, Math.round(req.register_bits)));
  const M = 1 << m;

  const subgroup = cyclicSubgroup(curve, G);
  const r = subgroup.length;
  if (r < 2) throw new Error("生成元阶 r < 2");
  const d = ((Math.round(req.secret_d) % r) + r) % r;
  if (d === 0) throw new Error(`私钥 d 必须满足 1 ≤ d < r = ${r}`);
  const Q = ecMul(curve, d, G);

  // amplitude accumulation per point-register outcome c (point = cG)
  const cosT = new Float64Array(M);
  const sinT = new Float64Array(M);
  for (let k = 0; k < M; k++) {
    cosT[k] = Math.cos((2 * Math.PI * k) / M);
    sinT[k] = Math.sin((2 * Math.PI * k) / M);
  }
  const cIndex = new Int32Array(M * M);
  for (let a = 0; a < M; a++) for (let b = 0; b < M; b++) cIndex[a * M + b] = (a + b * d) % r;

  const reAcc = new Float64Array(r);
  const imAcc = new Float64Array(r);
  const norm = 1 / (M * M);
  const noise = Math.max(0, Math.min(1, req.noise_prob));
  const heat: number[][] = [];
  for (let j1 = 0; j1 < M; j1++) {
    const row: number[] = [];
    for (let j2 = 0; j2 < M; j2++) {
      reAcc.fill(0);
      imAcc.fill(0);
      for (let a = 0; a < M; a++) {
        const pa = (a * j1) % M;
        for (let b = 0; b < M; b++) {
          const ph = (M - ((pa + b * j2) % M)) % M; // inverse QFT: e^{-2πi(...)/M}
          const c = cIndex[a * M + b];
          reAcc[c] += cosT[ph];
          imAcc[c] += sinT[ph];
        }
      }
      let prob = 0;
      for (let c = 0; c < r; c++) prob += (reAcc[c] * reAcc[c] + imAcc[c] * imAcc[c]) * norm * norm;
      row.push((1 - noise) * prob + noise / (M * M));
    }
    heat.push(row);
  }

  // classical post-processing: k_i = round(r j_i / M) mod r,  k2 ≡ d·k1 (mod r)
  const candidateFor = (j1: number, j2: number): number | null => {
    const k1 = Math.round((r * j1) / M) % r;
    const k2 = Math.round((r * j2) / M) % r;
    if (k1 === 0 || gcd(k1, r) !== 1) return null;
    const inv = modInv(k1, r);
    return inv === null ? null : (k2 * inv) % r;
  };
  const isValid = (cand: number | null) => cand !== null && cand > 0 && pointEq(ecMul(curve, cand, G), Q);

  const cells: EcdlpShorPeak[] = [];
  let success = 0;
  const votes = new Map<number, number>();
  for (let j1 = 0; j1 < M; j1++) {
    for (let j2 = 0; j2 < M; j2++) {
      const probability = heat[j1][j2];
      const cand = candidateFor(j1, j2);
      const valid = isValid(cand);
      if (valid && cand !== null) {
        success += probability;
        votes.set(cand, (votes.get(cand) ?? 0) + probability);
      }
      cells.push({ j1, j2, probability, candidate_d: cand, valid_key: valid, k1_mod_r: Math.round((r * j1) / M) % r, k2_mod_r: Math.round((r * j2) / M) % r });
    }
  }
  cells.sort((x, y) => y.probability - x.probability);
  let recovered: number | null = null;
  let bestVote = -1;
  votes.forEach((v, k) => {
    if (v > bestVote) {
      bestVote = v;
      recovered = k;
    }
  });

  const points = enumerateCurvePoints(curve);
  const pointBits = Math.max(1, Math.ceil(Math.log2(points.length + 1)));
  const totalQubits = 2 * m + 2 * pointBits;
  const sign = (v: number) => (v === 0 ? "" : ` + ${v === 1 ? "" : v}`);

  return {
    engine: "browser_exact_2d_iqft_statevector_offline",
    curve: {
      p: req.p,
      a: req.a,
      b: req.b,
      equation: `y^2 = x^3${req.a ? sign(req.a) + "x" : ""}${sign(req.b)} (mod ${req.p})`,
      group_order: points.length + 1,
      subgroup_order_r: r,
      generator: { x: req.gx, y: req.gy },
      public_key_Q: Q ? { x: Q.x, y: Q.y } : { x: null, y: null, infinity: true },
      curve_points: points,
    },
    quantum_circuit: {
      register_bits_m: m,
      total_qubits: totalQubits,
      hilbert_dim: 2 ** totalQubits,
      noise_prob: noise,
      ridge_equation: "k2 ≡ d·k1 (mod r)",
    },
    qft2d_heatmap: heat,
    top_peaks: cells.slice(0, 12),
    secret_d: d,
    recovered_d: recovered,
    verified: recovered !== null && recovered === d,
    success_probability: success,
    elapsed_ms: now() - t0,
  };
}

// ---------------------------------------------------------------- Grover PoW
/** Bijective 32-bit ARX avalanche mixer (murmur3 fmix32 + rotate/xor rounds). */
export function microHash32(x: number, seed: number): number {
  let h = (x ^ seed) >>> 0;
  h = Math.imul(h ^ (h >>> 16), 0x85ebca6b) >>> 0;
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35) >>> 0;
  h = (h ^ (h >>> 16)) >>> 0;
  h = (((h << 7) | (h >>> 25)) + 0x9e3779b9) >>> 0;
  h = Math.imul(h ^ (h >>> 15), 0x2c1b3c6d) >>> 0;
  return (h ^ (h >>> 12)) >>> 0;
}

const leadingZeros32 = (v: number) => (v === 0 ? 32 : Math.clz32(v));

export function simulateGroverPow(req: GroverPowRequest): GroverPowResponse {
  const t0 = now();
  const n = Math.max(4, Math.min(16, Math.round(req.n_qubits)));
  const N = 2 ** n;
  const dz = Math.max(1, Math.min(n, Math.round(req.difficulty_zero_bits)));
  const seed = Math.round(req.header_seed) >>> 0;
  const marked: Array<{ nonce: number; digest: number }> = [];
  for (let x = 0; x < N; x++) {
    const h = microHash32(x, seed);
    if (leadingZeros32(h) >= dz) marked.push({ nonce: x, digest: h });
  }
  const M = marked.length;
  const theta = M > 0 ? Math.asin(Math.sqrt(M / N)) : 0;
  const kMax = Math.max(1, Math.min(400, Math.round(req.max_iterations)));
  const trajectory = [];
  let classicalMiss = 1;
  for (let k = 0; k <= kMax; k++) {
    if (k > 0) classicalMiss *= Math.max(0, (N - M - (k - 1)) / (N - (k - 1)));
    trajectory.push({
      iteration: k,
      target_probability: M > 0 ? Math.sin((2 * k + 1) * theta) ** 2 : 0,
      classical_cumulative_prob: M > 0 ? 1 - classicalMiss : 0,
    });
  }
  const optimal = M > 0 ? Math.floor((Math.PI / 4) * Math.sqrt(N / M)) : 0;
  const pOpt = M > 0 ? Math.sin((2 * optimal + 1) * theta) ** 2 : 0;
  return {
    engine: "browser_exact_grover_two_subspace_offline",
    n_qubits: n,
    search_space_N: N,
    difficulty_zero_bits: dz,
    matching_solutions_M: M,
    optimal_iterations: optimal,
    classical_single_try_prob: M / N,
    quantum_peak_prob: Math.max(...trajectory.map((t) => t.target_probability)),
    quadratic_speedup_factor: M > 0 ? N / M / Math.max(1, optimal) : 0,
    trajectory,
    winning_nonces: marked.slice(0, 12).map((w) => ({
      nonce: w.nonce,
      nonce_hex: `0x${w.nonce.toString(16).padStart(Math.ceil(n / 4), "0")}`,
      digest_bits: w.digest.toString(2).padStart(32, "0"),
      probability: pOpt / M,
    })),
    elapsed_ms: now() - t0,
  };
}

// ---------------------------------------------------------------- FTQC resources (analytic model)
interface ArchModel {
  id: string;
  name: string;
  pth: number;
  toffoli: number;
  logical: number;
  factories: number;
  /** physical qubits per logical patch as a function of distance */
  patch: (d: number) => number;
  fixedD?: number[];
}

const ARCHS: ArchModel[] = [
  { id: "surface_2d", name: "2D Surface Code", pth: 0.01, toffoli: 1.26e11, logical: 2330, factories: 28, patch: (d) => 2 * d * d * 1.5 },
  { id: "xzzx_biased", name: "XZZX Biased", pth: 0.018, toffoli: 1.26e11, logical: 2330, factories: 28, patch: (d) => 2 * d * d * 1.35 },
  { id: "litinski_active_volume", name: "Litinski Active-Volume", pth: 0.01, toffoli: 5.0e7, logical: 2330, factories: 4, patch: (d) => 2 * d * d * 1.1 },
  { id: "ibm_gross_qldpc", name: "IBM Gross qLDPC", pth: 0.008, toffoli: 1.26e11, logical: 2330, factories: 28, patch: (d) => (288 / 12) * (d / 12) ** 2, fixedD: [12, 18, 24, 30] },
];

function solveArch(arch: ArchModel, p: number, tauNs: number, target: number) {
  const candidates = arch.fixedD ?? Array.from({ length: 40 }, (_, i) => 3 + 2 * i);
  let chosen = candidates[candidates.length - 1];
  let cycles = 0;
  for (const d of candidates) {
    const pl = 0.1 * Math.pow(p / arch.pth, (d + 1) / 2);
    cycles = (arch.toffoli * d) / arch.factories;
    const fail = arch.logical * cycles * pl;
    chosen = d;
    if (fail <= target) break;
  }
  cycles = (arch.toffoli * chosen) / arch.factories;
  const factoryFootprint = 12 * 2 * chosen * chosen;
  const physical = Math.round(arch.logical * arch.patch(chosen) + arch.factories * factoryFootprint);
  return { d: chosen, physical, seconds: cycles * tauNs * 1e-9 };
}

export function estimateFtqcBitcoin(req: FtqcBitcoinRequest): FtqcBitcoinResponse {
  const t0 = now();
  const p = Math.max(1e-5, Math.min(9e-3, req.physical_error_rate));
  const tau = Math.max(1, req.cycle_time_ns);
  const target = Math.max(1e-6, Math.min(0.5, req.target_logical_failure));
  const architectures: FtqcArchitectureEstimate[] = ARCHS.map((arch) => {
    const s = solveArch(arch, p, tau, target);
    return {
      arch_id: arch.id,
      arch_name: arch.name,
      code_distance_d: s.d,
      logical_qubits: arch.logical,
      toffoli_gates: arch.toffoli,
      t_factories: arch.factories,
      physical_qubits: s.physical,
      break_time_sec: s.seconds,
      break_time_hours: s.seconds / 3600,
      breaks_static_p2pk_p2tr: s.seconds < 30 * 86400,
      breaks_mempool_600s: s.seconds <= 600,
      breaks_congestion_3600s: s.seconds <= 3600,
    };
  });
  const surface = architectures[0];
  const qldpc = architectures[3];
  const targets: FtqcTargetComparison[] = [
    { target: "secp256k1 P2PK / P2TR (静态裸公钥)", algorithm: "Shor ECDLP", classical_security_bits: 128, quantum_security_bits: 0, logical_qubits: 2330, physical_qubits_surface: surface.physical_qubits, physical_qubits_qldpc: qldpc.physical_qubits, estimated_runtime_sec: surface.break_time_sec, threat_level: "CRITICAL" },
    { target: "Mempool P2PKH / P2WPKH (花费时暴露)", algorithm: "Shor ECDLP · 600s 抢跑", classical_security_bits: 128, quantum_security_bits: 0, logical_qubits: 2330, physical_qubits_surface: surface.physical_qubits, physical_qubits_qldpc: qldpc.physical_qubits, estimated_runtime_sec: surface.break_time_sec, threat_level: surface.break_time_sec <= 600 ? "CRITICAL" : "HIGH" },
    { target: "RSA-2048", algorithm: "Shor 整数分解", classical_security_bits: 112, quantum_security_bits: 0, logical_qubits: 1399, physical_qubits_surface: 1.0e6, physical_qubits_qldpc: 4.2e5, estimated_runtime_sec: 5 * 86400, threat_level: "HIGH" },
    { target: "RSA-4096", algorithm: "Shor 整数分解", classical_security_bits: 152, quantum_security_bits: 0, logical_qubits: 2 * 4096 + 2, physical_qubits_surface: 6.0e6, physical_qubits_qldpc: 2.4e6, estimated_runtime_sec: 40 * 86400, threat_level: "HIGH" },
    { target: "SHA-256d PoW / HASH160 原像", algorithm: "Grover 振幅放大", classical_security_bits: 256, quantum_security_bits: 128, logical_qubits: 2402, physical_qubits_surface: null, physical_qubits_qldpc: null, estimated_runtime_sec: null, threat_level: "LOW" },
    { target: "ML-KEM-768 / ML-DSA-65", algorithm: "格基归约 (无已知量子加速)", classical_security_bits: 192, quantum_security_bits: 192, logical_qubits: null, physical_qubits_surface: null, physical_qubits_qldpc: null, estimated_runtime_sec: null, threat_level: "SAFE" },
    { target: "SLH-DSA-SHAKE-128s", algorithm: "哈希签名 (仅 Grover 二次)", classical_security_bits: 128, quantum_security_bits: 128, logical_qubits: null, physical_qubits_surface: null, physical_qubits_qldpc: null, estimated_runtime_sec: null, threat_level: "SAFE" },
  ];
  const timeline: FtqcTimelinePoint[] = [];
  for (let i = 0; i < 14; i++) {
    const pe = Math.pow(10, -4 + (i / 13) * (Math.log10(6e-3) + 4));
    const s = solveArch(ARCHS[0], pe, tau, target);
    const q = solveArch(ARCHS[3], pe, tau, target);
    timeline.push({ physical_error_rate: pe, surface_qubits: s.physical, qldpc_qubits: q.physical, surface_break_sec: s.seconds, qldpc_break_sec: q.seconds });
  }
  return {
    engine: "browser_analytic_ftqc_model_offline",
    bitcoin_mempool_window_sec: 600,
    congestion_window_sec: 3600,
    architectures,
    targets_comparison: targets,
    timeline_curve: timeline,
    elapsed_ms: now() - t0,
  };
}

