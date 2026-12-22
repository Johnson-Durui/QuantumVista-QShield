/**
 * QuantumVista Browser Core — Quantum Algorithms & Industry Applications
 * 包含：Grover 搜索、BB84 量子密码通信、三比特量子纠错与 ZNE、从头算 STO-3G 氢分子 VQE、QAOA 最大割、QML 量子分类器。
 */

import {
  createZeroState,
  applyGateInPlace,
  expectPauliState,
  simulateNoisyDensityMatrix,
} from "./simulator.mjs";

// ============================================================================
// 1. Grover 量子无序搜索 (Amplitude Amplification)
// ============================================================================
export function runGroverTimeline(numQubits = 4, targetIndex = 11, maxSteps = 5) {
  const dim = 1 << numQubits;
  const optimalStep = Math.max(1, Math.round((Math.PI / 4) * Math.sqrt(dim) - 0.5));
  let amps = new Float64Array(dim).fill(1 / Math.sqrt(dim));

  const steps = [{
    step: 0,
    phaseNote: "初始均匀叠加态：每个宝箱振幅完全相等 (1/√N)",
    amplitudes: Array.from(amps),
    probabilities: Array.from(amps, (a) => a * a),
    targetProb: 1 / dim,
    meanAmp: 1 / Math.sqrt(dim),
  }];

  for (let s = 1; s <= maxSteps; s++) {
    // Oracle 相位翻转
    const afterOracle = Float64Array.from(amps);
    afterOracle[targetIndex] = -afterOracle[targetIndex];
    // 均值镜面反射扩散算子
    let sum = 0;
    for (let i = 0; i < dim; i++) sum += afterOracle[i];
    const mean = sum / dim;
    amps = Float64Array.from(afterOracle, (a) => 2 * mean - a);

    steps.push({
      step: s,
      phaseNote: s <= optimalStep
        ? `第 ${s} 轮振幅放大：Oracle 标记负号 + 均值反射，目标概率跃升！`
        : `第 ${s} 轮（过旋转区）：量子态是几何旋转，超过最优步数反而会转过头！`,
      amplitudes: Array.from(amps),
      probabilities: Array.from(amps, (a) => a * a),
      targetProb: amps[targetIndex] ** 2,
      meanAmp: mean,
    });
  }

  return { numQubits, dim, targetIndex, optimalStep, classicalAvg: dim / 2, steps };
}

// ============================================================================
// 2. BB84 量子密钥分发与黑客窃听攻防 (BB84 QKD + OTP Cipher)
// ============================================================================
const POL_ARROW = { "+0": "↑", "+1": "→", "x0": "↗", "x1": "↘" };

export function simulateBB84Protocol({
  numPhotons = 64,
  eavesdropRate = 0.0,
  channelNoise = 0.01,
  threshold = 0.11,
} = {}) {
  const events = [];
  const siftedAlice = [];
  const siftedBob = [];

  for (let i = 0; i < numPhotons; i++) {
    const aliceBit = Math.random() < 0.5 ? 0 : 1;
    const aliceBasis = Math.random() < 0.5 ? "+" : "x";
    let curBit = aliceBit;
    let curBasis = aliceBasis;

    const intercepted = Math.random() < eavesdropRate;
    let eveBasis = null;
    let eveBit = null;
    if (intercepted) {
      eveBasis = Math.random() < 0.5 ? "+" : "x";
      eveBit = eveBasis === curBasis ? curBit : (Math.random() < 0.5 ? 0 : 1);
      curBasis = eveBasis;
      curBit = eveBit;
    }

    const bobBasis = Math.random() < 0.5 ? "+" : "x";
    let bobBit = bobBasis === curBasis ? curBit : (Math.random() < 0.5 ? 0 : 1);
    if (Math.random() < channelNoise) bobBit ^= 1;

    const matched = aliceBasis === bobBasis;
    const error = matched && aliceBit !== bobBit;
    if (matched) {
      siftedAlice.push(aliceBit);
      siftedBob.push(bobBit);
    }

    events.push({
      index: i,
      aliceBit,
      aliceBasis,
      aliceArrow: POL_ARROW[`${aliceBasis}${aliceBit}`],
      intercepted,
      eveBasis,
      eveBit,
      eveArrow: intercepted ? POL_ARROW[`${eveBasis}${eveBit}`] : null,
      bobBasis,
      bobBit,
      matched,
      error,
    });
  }

  const errors = siftedAlice.reduce((acc, b, idx) => acc + (b !== siftedBob[idx] ? 1 : 0), 0);
  const qber = siftedAlice.length > 0 ? errors / siftedAlice.length : 0;
  const alarm = qber > threshold;
  const finalKey = alarm ? [] : siftedBob;

  return {
    numPhotons,
    eavesdropRate,
    siftedCount: siftedAlice.length,
    errorCount: errors,
    qber,
    threshold,
    alarm,
    finalKey,
    events,
  };
}

export function otpEncryptDecrypt(message, keyBits) {
  if (!keyBits || keyBits.length === 0) {
    return { blocked: true, cipherHex: "", decrypted: "" };
  }
  const encoder = new TextEncoder();
  const decoder = new TextDecoder();
  const bytes = encoder.encode(message);
  const cipher = new Uint8Array(bytes.length);
  const plainOut = new Uint8Array(bytes.length);

  let cursor = 0;
  for (let i = 0; i < bytes.length; i++) {
    let mask = 0;
    for (let b = 0; b < 8; b++) {
      mask = (mask << 1) | keyBits[(cursor + b) % keyBits.length];
    }
    cursor += 8;
    cipher[i] = bytes[i] ^ mask;
    plainOut[i] = cipher[i] ^ mask;
  }

  const cipherHex = Array.from(cipher, (b) => b.toString(16).padStart(2, "0")).join("");
  return {
    blocked: false,
    cipherHex,
    decrypted: decoder.decode(plainOut),
  };
}

// ============================================================================
// 3. 三比特量子纠错 (3-Qubit QEC) 与零噪声外推 (ZNE)
// ============================================================================
export function runThreeQubitQEC({
  theta = 1.15,
  phi = 0.65,
  errorType = "bit_flip", // 'bit_flip' | 'phase_flip' | 'none'
  corruptedQubit = 1,
} = {}) {
  const secret0r = Math.cos(theta / 2), secret0i = 0;
  const secret1r = Math.cos(phi) * Math.sin(theta / 2);
  const secret1i = Math.sin(phi) * Math.sin(theta / 2);

  // 无纠错裸比特受攻击后的残余保真度
  const bare = createZeroState(1);
  applyGateInPlace(bare, { name: "u3", targets: [0], params: [theta, phi, 0] });
  if (errorType === "bit_flip") applyGateInPlace(bare, { name: "x", targets: [0] });
  else if (errorType === "phase_flip") applyGateInPlace(bare, { name: "z", targets: [0] });
  const ovR = secret0r * bare.re[0] + secret0i * bare.im[0] + secret1r * bare.re[1] + secret1i * bare.im[1];
  const ovI = secret0r * bare.im[0] - secret0i * bare.re[0] + secret1r * bare.im[1] - secret1i * bare.re[1];
  const unprotectedFidelity = ovR * ovR + ovI * ovI;

  // 5 比特纠错电路 (q0..q2 数据比特, q3..q4 伴随式诊断比特)
  const st = createZeroState(5);
  const isPhase = errorType === "phase_flip";
  applyGateInPlace(st, { name: "u3", targets: [0], params: [theta, phi, 0] });
  applyGateInPlace(st, { name: "cx", controls: [0], targets: [1] });
  applyGateInPlace(st, { name: "cx", controls: [0], targets: [2] });
  if (isPhase) {
    for (const q of [0, 1, 2]) applyGateInPlace(st, { name: "h", targets: [q] });
  }

  if (errorType === "bit_flip") applyGateInPlace(st, { name: "x", targets: [corruptedQubit] });
  else if (isPhase) applyGateInPlace(st, { name: "z", targets: [corruptedQubit] });

  if (isPhase) {
    for (const q of [0, 1, 2]) applyGateInPlace(st, { name: "h", targets: [q] });
  }
  applyGateInPlace(st, { name: "cx", controls: [0], targets: [3] });
  applyGateInPlace(st, { name: "cx", controls: [1], targets: [3] });
  applyGateInPlace(st, { name: "cx", controls: [1], targets: [4] });
  applyGateInPlace(st, { name: "cx", controls: [2], targets: [4] });

  // 读取辅助比特伴随式 (s3, s4)
  let maxP = -1, bestIdx = 0;
  for (let i = 0; i < st.re.length; i++) {
    const p = st.re[i] ** 2 + st.im[i] ** 2;
    if (p > maxP) { maxP = p; bestIdx = i; }
  }
  const s3 = (bestIdx >> 3) & 1;
  const s4 = (bestIdx >> 4) & 1;

  let diagnosedQubit = null;
  if (s3 === 1 && s4 === 0) diagnosedQubit = 0;
  else if (s3 === 1 && s4 === 1) diagnosedQubit = 1;
  else if (s3 === 0 && s4 === 1) diagnosedQubit = 2;

  if (diagnosedQubit !== null) {
    applyGateInPlace(st, { name: "x", targets: [diagnosedQubit] });
  }
  applyGateInPlace(st, { name: "cx", controls: [0], targets: [2] });
  applyGateInPlace(st, { name: "cx", controls: [0], targets: [1] });

  // 计算恢复后 q0 的偏迹保真度
  let rho00 = 0, rho11 = 0, rho01r = 0, rho01i = 0;
  for (let idx = 0; idx < st.re.length; idx++) {
    if ((idx & 1) === 0) {
      const i1 = idx | 1;
      rho00 += st.re[idx] ** 2 + st.im[idx] ** 2;
      rho11 += st.re[i1] ** 2 + st.im[i1] ** 2;
      rho01r += st.re[idx] * st.re[i1] + st.im[idx] * st.im[i1];
      rho01i += st.im[idx] * st.re[i1] - st.re[idx] * st.im[i1];
    }
  }
  const c0Sq = secret0r ** 2 + secret0i ** 2;
  const c1Sq = secret1r ** 2 + secret1i ** 2;
  // c0*conj(c1)*conj(rho01) + conj(c0)*c1*rho01 = 2 * Re(conj(c0)*c1*rho01)
  const crossR = secret0r * secret1r + secret0i * secret1i;
  const crossI = secret0r * secret1i - secret0i * secret1r;
  const recoveredFidelity = Math.min(1, Math.max(0, c0Sq * rho00 + c1Sq * rho11 + 2 * (crossR * rho01r - crossI * rho01i)));

  return {
    syndrome: `${s3}${s4}`,
    diagnosedQubit,
    unprotectedFidelity,
    recoveredFidelity,
  };
}

export function runZneExtrapolation(baseDepol2q = 0.03) {
  const ops = [
    { name: "h", targets: [0] },
    { name: "cx", controls: [0], targets: [1] },
    { name: "cx", controls: [0], targets: [1] },
    { name: "cx", controls: [0], targets: [1] },
  ];
  const scales = [1, 2, 3];
  const ys = scales.map((s) => {
    const dm = simulateNoisyDensityMatrix(2, ops, {
      depolarizing1q: 0.005 * s,
      depolarizing2q: baseDepol2q * s,
    });
    return dm.expectPauli({ 0: "Z", 1: "Z" });
  });

  // Lagrange polynomial evaluation at scale x => L(x)
  const evalPoly = (x) => {
    let val = 0;
    for (let i = 0; i < scales.length; i++) {
      let w = 1;
      for (let j = 0; j < scales.length; j++) {
        if (i !== j) w *= (x - scales[j]) / (scales[i] - scales[j]);
      }
      val += w * ys[i];
    }
    return val;
  };

  const curveXs = [];
  const curveYs = [];
  for (let i = 0; i <= 40; i++) {
    const x = (3.2 * i) / 40;
    curveXs.push(x);
    curveYs.push(evalPoly(x));
  }

  return {
    ideal: 1.0,
    unmitigated: ys[0],
    mitigated: evalPoly(0),
    scales,
    measured: ys,
    curveXs,
    curveYs,
  };
}

// ============================================================================
// 4. 从头算 STO-3G 氢分子 VQE 变分本征求解器 (Ab-Initio Quantum Chemistry)
// ============================================================================
const ZETA2 = 1.24 * 1.24;
const ALPHAS = [0.109818 * ZETA2, 0.405771 * ZETA2, 2.227660 * ZETA2];
const COEFS = [0.444635, 0.535328, 0.154329];
const NORMS = COEFS.map((c, idx) => c * Math.pow((2 * ALPHAS[idx]) / Math.PI, 0.75));
const BOHR = 0.529177210903;

function erfApprox(x) {
  // Abramowitz & Stegun 7.1.26 (精度 1.5e-7)
  const sign = x < 0 ? -1 : 1;
  const ax = Math.abs(x);
  const t = 1.0 / (1.0 + 0.3275911 * ax);
  const y = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-ax * ax);
  return sign * y;
}

function boysF0(t) {
  if (t < 1e-8) return 1.0 - t / 3.0 + (t * t) / 10.0;
  return 0.5 * Math.sqrt(Math.PI / t) * erfApprox(Math.sqrt(t));
}

export function computeH2Hamiltonian(bondAngstrom) {
  const R = bondAngstrom / BOHR;
  const pos = [0, R];

  const overlap = (A, B) => {
    const d2 = (pos[A] - pos[B]) ** 2;
    let s = 0;
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        const p = ALPHAS[i] + ALPHAS[j];
        s += NORMS[i] * NORMS[j] * Math.pow(Math.PI / p, 1.5) * Math.exp((-ALPHAS[i] * ALPHAS[j] / p) * d2);
      }
    }
    return s;
  };

  const kinetic = (A, B) => {
    const d2 = (pos[A] - pos[B]) ** 2;
    let t = 0;
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        const ai = ALPHAS[i], aj = ALPHAS[j], p = ai + aj, mu = (ai * aj) / p;
        t += NORMS[i] * NORMS[j] * mu * (3 - 2 * mu * d2) * Math.pow(Math.PI / p, 1.5) * Math.exp(-mu * d2);
      }
    }
    return t;
  };

  const nucAttr = (A, B, C) => {
    const d2 = (pos[A] - pos[B]) ** 2;
    let v = 0;
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        const ai = ALPHAS[i], aj = ALPHAS[j], p = ai + aj;
        const rp = (ai * pos[A] + aj * pos[B]) / p;
        v += -NORMS[i] * NORMS[j] * ((2 * Math.PI) / p) * Math.exp((-ai * aj / p) * d2) * boysF0(p * (rp - pos[C]) ** 2);
      }
    }
    return v;
  };

  const twoElec = (A, B, C, D) => {
    const dab2 = (pos[A] - pos[B]) ** 2;
    const dcd2 = (pos[C] - pos[D]) ** 2;
    let val = 0;
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        const ai = ALPHAS[i], aj = ALPHAS[j], p = ai + aj;
        const rp = (ai * pos[A] + aj * pos[B]) / p;
        const ab = NORMS[i] * NORMS[j] * Math.exp((-ai * aj / p) * dab2);
        for (let k = 0; k < 3; k++) {
          for (let l = 0; l < 3; l++) {
            const ak = ALPHAS[k], al = ALPHAS[l], q = ak + al;
            const rq = (ak * pos[C] + al * pos[D]) / q;
            val += ab * NORMS[k] * NORMS[l] * ((2 * Math.pow(Math.PI, 2.5)) / (p * q * Math.sqrt(p + q))) *
              Math.exp((-ak * al / q) * dcd2) * boysF0(((p * q) / (p + q)) * (rp - rq) ** 2);
          }
        }
      }
    }
    return val;
  };

  const s12 = overlap(0, 1);
  const h11 = kinetic(0, 0) + nucAttr(0, 0, 0) + nucAttr(0, 0, 1);
  const h12 = kinetic(0, 1) + nucAttr(0, 1, 0) + nucAttr(0, 1, 1);
  const cg = 1 / Math.sqrt(2 * (1 + s12));
  const cu = 1 / Math.sqrt(2 * (1 - s12));

  const hgg = 2 * cg * cg * (h11 + h12);
  const huu = 2 * cu * cu * (h11 - h12);
  const j1111 = twoElec(0, 0, 0, 0);
  const j1122 = twoElec(0, 0, 1, 1);
  const j1212 = twoElec(0, 1, 0, 1);
  const j1112 = twoElec(0, 0, 0, 1);

  const gggg = (cg ** 4) * (2 * j1111 + 2 * j1122 + 4 * j1212 + 8 * j1112);
  const uuuu = (cu ** 4) * (2 * j1111 + 2 * j1122 + 4 * j1212 - 8 * j1112);
  const gguu = (cg ** 2) * (cu ** 2) * (2 * j1111 + 2 * j1122 - 4 * j1212);
  const gugu = (cg ** 2) * (cu ** 2) * (2 * j1111 - 2 * j1122);
  const enuc = 1 / R;

  const e01 = 2 * hgg + gggg + enuc;
  const e10 = 2 * huu + uuuu + enuc;
  const e00 = hgg + huu + gguu + enuc;
  const e11 = hgg + huu + gguu - gugu + enuc;

  const coeffs = {
    I: 0.25 * (e00 + e01 + e10 + e11),
    Z0: 0.25 * (e00 - e01 + e10 - e11),
    Z1: 0.25 * (e00 + e01 - e10 - e11),
    Z0Z1: 0.25 * (e00 - e01 - e10 + e11),
    X0X1: 0.5 * gugu,
    Y0Y1: 0.5 * gugu,
  };
  const avg = 0.5 * (e01 + e10);
  const diff = 0.5 * (e10 - e01);
  const exactFci = avg - Math.sqrt(diff * diff + gugu * gugu);

  return { bondAngstrom, coeffs, hfEnergy: e01, exactFci };
}

export function evaluateH2AnsatzEnergy(theta, coeffs) {
  const st = createZeroState(2);
  applyGateInPlace(st, { name: "x", targets: [0] });
  applyGateInPlace(st, { name: "ry", targets: [1], params: [theta] });
  applyGateInPlace(st, { name: "cx", controls: [1], targets: [0] });
  return (
    coeffs.I +
    coeffs.Z0 * expectPauliState(st, { 0: "Z" }) +
    coeffs.Z1 * expectPauliState(st, { 1: "Z" }) +
    coeffs.Z0Z1 * expectPauliState(st, { 0: "Z", 1: "Z" }) +
    coeffs.X0X1 * expectPauliState(st, { 0: "X", 1: "X" }) +
    coeffs.Y0Y1 * expectPauliState(st, { 0: "Y", 1: "Y" })
  );
}

export function solveVqeH2(bondAngstrom = 0.74, steps = 28, lr = 0.85) {
  const ham = computeH2Hamiltonian(bondAngstrom);
  let theta = 0;
  const history = [];
  for (let s = 0; s < steps; s++) {
    const e = evaluateH2AnsatzEnergy(theta, ham.coeffs);
    history.push({ step: s, theta, energy: e });
    const ep = evaluateH2AnsatzEnergy(theta + Math.PI / 2, ham.coeffs);
    const em = evaluateH2AnsatzEnergy(theta - Math.PI / 2, ham.coeffs);
    const grad = 0.5 * (ep - em);
    if (Math.abs(grad) < 1e-7) break;
    theta -= lr * grad;
  }
  const vqeEnergy = evaluateH2AnsatzEnergy(theta, ham.coeffs);
  return {
    ...ham,
    vqeEnergy,
    optimalTheta: theta,
    errorHartree: Math.abs(vqeEnergy - ham.exactFci),
    chemicalAccuracy: Math.abs(vqeEnergy - ham.exactFci) < 0.0016,
    history,
  };
}

export function computeH2PotentialSurface() {
  const distances = [];
  const hfCurve = [];
  const fciCurve = [];
  const vqeCurve = [];
  for (let r = 0.30; r <= 2.45; r += 0.10) {
    const d = Number(r.toFixed(2));
    const sol = solveVqeH2(d, 22, 0.85);
    distances.push(d);
    hfCurve.push(sol.hfEnergy);
    fciCurve.push(sol.exactFci);
    vqeCurve.push(sol.vqeEnergy);
  }
  return { distances, hfCurve, fciCurve, vqeCurve };
}

// ============================================================================
// 5. QAOA 组合优化最大割 (Graph Max-Cut) & 6. QML 变分量子分类器
// ============================================================================
export function solveQaoaMaxCut(numNodes, edges, gridRes = 16) {
  const dim = 1 << numNodes;
  const cutValues = new Int32Array(dim);
  let maxCut = 0;
  for (let idx = 0; idx < dim; idx++) {
    let c = 0;
    for (const [u, v] of edges) {
      if (((idx >> u) & 1) !== ((idx >> v) & 1)) c++;
    }
    cutValues[idx] = c;
    if (c > maxCut) maxCut = c;
  }

  const evalPoint = (gamma, beta) => {
    const st = createZeroState(numNodes);
    for (let q = 0; q < numNodes; q++) applyGateInPlace(st, { name: "h", targets: [q] });
    for (const [u, v] of edges) {
      applyGateInPlace(st, { name: "cx", controls: [u], targets: [v] });
      applyGateInPlace(st, { name: "rz", targets: [v], params: [gamma] });
      applyGateInPlace(st, { name: "cx", controls: [u], targets: [v] });
    }
    for (let q = 0; q < numNodes; q++) {
      applyGateInPlace(st, { name: "rx", targets: [q], params: [2 * beta] });
    }
    let expCut = 0;
    const probs = new Float64Array(dim);
    for (let idx = 0; idx < dim; idx++) {
      const p = st.re[idx] ** 2 + st.im[idx] ** 2;
      probs[idx] = p;
      expCut += p * cutValues[idx];
    }
    return { expCut, probs };
  };

  let bestGamma = 0.6, bestBeta = 0.4, bestExp = -1;
  const heatmap = [];
  for (let gi = 0; gi < gridRes; gi++) {
    const gamma = (Math.PI * (gi + 0.5)) / gridRes;
    const row = [];
    for (let bi = 0; bi < gridRes; bi++) {
      const beta = (0.5 * Math.PI * (bi + 0.5)) / gridRes;
      const { expCut } = evalPoint(gamma, beta);
      row.push(expCut);
      if (expCut > bestExp) {
        bestExp = expCut;
        bestGamma = gamma;
        bestBeta = beta;
      }
    }
    heatmap.push(row);
  }

  const bestEval = evalPoint(bestGamma, bestBeta);
  let topIdx = 0;
  for (let i = 1; i < dim; i++) {
    if (bestEval.probs[i] > bestEval.probs[topIdx]) topIdx = i;
  }

  return {
    numNodes,
    edges,
    exactMaxCut: maxCut,
    expectedCut: bestExp,
    approxRatio: maxCut > 0 ? bestExp / maxCut : 1,
    bestGamma,
    bestBeta,
    bestPartitionMask: topIdx,
    bestPartitionBitstring: topIdx.toString(2).padStart(numNodes, "0"),
    bestPartitionCut: cutValues[topIdx],
    probabilities: Array.from(bestEval.probs),
    cutValues: Array.from(cutValues),
    heatmap,
  };
}

export class BrowserVQC {
  constructor(numLayers = 2) {
    this.numLayers = numLayers;
    this.weights = Array.from({ length: 4 * numLayers + 2 }, (_, i) => 0.55 * Math.sin(i + 1.2));
    this.bias = 0.0;
  }

  predictScore(x1, x2, weights = this.weights, bias = this.bias) {
    const st = createZeroState(2);
    applyGateInPlace(st, { name: "h", targets: [0] });
    applyGateInPlace(st, { name: "h", targets: [1] });
    for (let l = 0; l < this.numLayers; l++) {
      applyGateInPlace(st, { name: "rz", targets: [0], params: [x1 * Math.PI] });
      applyGateInPlace(st, { name: "rz", targets: [1], params: [x2 * Math.PI] });
      applyGateInPlace(st, { name: "cx", controls: [0], targets: [1] });
      applyGateInPlace(st, { name: "rz", targets: [1], params: [x1 * x2 * Math.PI] });
      applyGateInPlace(st, { name: "cx", controls: [0], targets: [1] });

      const base = 4 * l;
      applyGateInPlace(st, { name: "ry", targets: [0], params: [weights[base]] });
      applyGateInPlace(st, { name: "rz", targets: [0], params: [weights[base + 1]] });
      applyGateInPlace(st, { name: "ry", targets: [1], params: [weights[base + 2]] });
      applyGateInPlace(st, { name: "rz", targets: [1], params: [weights[base + 3]] });
      applyGateInPlace(st, { name: "cz", controls: [0], targets: [1] });
    }
    applyGateInPlace(st, { name: "ry", targets: [0], params: [weights[weights.length - 2]] });
    applyGateInPlace(st, { name: "ry", targets: [1], params: [weights[weights.length - 1]] });
    return expectPauliState(st, { 0: "Z", 1: "Z" }) + bias;
  }

  stepEpoch(dataset, lr = 0.4) {
    const n = dataset.length;
    const preds = dataset.map(([x1, x2]) => this.predictScore(x1, x2));
    let loss = 0, correct = 0;
    dataset.forEach(([,, y], idx) => {
      loss += (preds[idx] - y) ** 2;
      if ((preds[idx] >= 0 ? 1 : -1) === y) correct++;
    });
    loss /= n;

    const grads = new Float64Array(this.weights.length);
    for (let p = 0; p < this.weights.length; p++) {
      const wp = [...this.weights], wm = [...this.weights];
      wp[p] += Math.PI / 2;
      wm[p] -= Math.PI / 2;
      let g = 0;
      for (let i = 0; i < n; i++) {
        const [x1, x2, y] = dataset[i];
        const ds = 0.5 * (this.predictScore(x1, x2, wp) - this.predictScore(x1, x2, wm));
        g += 2 * (preds[i] - y) * ds;
      }
      grads[p] = g / n;
    }
    let bGrad = 0;
    for (let i = 0; i < n; i++) bGrad += (2 * (preds[i] - dataset[i][2])) / n;

    for (let p = 0; p < this.weights.length; p++) this.weights[p] -= lr * grads[p];
    this.bias -= 0.5 * lr * bGrad;

    return { loss, accuracy: correct / n };
  }
}
