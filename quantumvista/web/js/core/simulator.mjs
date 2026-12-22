/**
 * QuantumVista Browser Core — Statevector, Kraus Noise, OpenQASM 2.0 & Topology Router
 * 零外部依赖原生 ES Module，支持 GitHub Pages 纯静态毫秒级量子物理计算与 Node.js 单元测试。
 */

export const INV_SQRT2 = Math.SQRT1_2;

export const GATE_META = {
  h: { label: "H", title: "阿达玛门 (Hadamard)", plain: "制造均匀叠加态：把确定的 0 或 1 变成旋转中的量子硬币", color: "#38bdf8", arity: 1, params: 0 },
  x: { label: "X", title: "泡利-X 门 (量子非门)", plain: "比特翻转：把 |0⟩ 变成 |1⟩，|1⟩ 变成 |0⟩（绕 X 轴转 180°）", color: "#f43f5e", arity: 1, params: 0 },
  y: { label: "Y", title: "泡利-Y 门", plain: "同时翻转比特并附加虚数相位 i（绕 Y 轴转 180°）", color: "#fb923c", arity: 1, params: 0 },
  z: { label: "Z", title: "泡利-Z 门 (相位翻转)", plain: "概率不变，但把 |1⟩ 的相位变成负号 -|1⟩（绕 Z 轴转 180°）", color: "#a855f7", arity: 1, params: 0 },
  s: { label: "S", title: "S 相位门 (√Z)", plain: "给 |1⟩ 增加 90° 相位（绕 Z 轴转 π/2）", color: "#c084fc", arity: 1, params: 0 },
  t: { label: "T", title: "T 门 (π/8 门)", plain: "容错通用量子计算的关键非 Clifford 门（绕 Z 轴转 45°）", color: "#e879f9", arity: 1, params: 0 },
  sx: { label: "√X", title: "√X 门 (超导原生门)", plain: "旋转半个翻转角（90°），做两次等于一个 X 门", color: "#fb7185", arity: 1, params: 0 },
  rx: { label: "Rx", title: "Rx(θ) 旋转门", plain: "绕布洛赫球 X 轴连续旋转任意角度 θ", color: "#f87171", arity: 1, params: 1 },
  ry: { label: "Ry", title: "Ry(θ) 旋转门", plain: "绕布洛赫球 Y 轴连续调节 |0⟩ 与 |1⟩ 的概率比例", color: "#fbbf24", arity: 1, params: 1 },
  rz: { label: "Rz", title: "Rz(θ) 虚拟相位门", plain: "绕 Z 轴连续调节相对相位（超导芯片上零耗时虚拟门！）", color: "#818cf8", arity: 1, params: 1 },
  cx: { label: "CNOT", title: "受控非门 (纠缠制造机)", plain: "如果控制比特是 1，就把目标比特翻转——制造量子纠缠的核心！", color: "#10b981", arity: 2, params: 0 },
  cz: { label: "CZ", title: "受控相位门", plain: "只有当两个比特都是 1 时，才翻转相位符号为负", color: "#14b8a6", arity: 2, params: 0 },
  swap: { label: "SWAP", title: "量子态交换门", plain: "把两根量子导线上的量子态互换位置（芯片路由常用）", color: "#eab308", arity: 2, params: 0 },
  ccx: { label: "CCX", title: "Toffoli 双控非门", plain: "只有两个控制比特同时为 1 时，才翻转目标比特", color: "#22d3ee", arity: 3, params: 0 },
};

export const CHIP_TOPOLOGIES = {
  ALL_TO_ALL_5Q: {
    name: "ALL_TO_ALL_5Q",
    title: "全连接拓扑 (离子阱架构)",
    numQubits: 5,
    edges: [[0,1],[0,2],[0,3],[0,4],[1,2],[1,3],[1,4],[2,3],[2,4],[3,4]],
    coords: [[0.5,0.12],[0.88,0.4],[0.73,0.85],[0.27,0.85],[0.12,0.4]],
    desc: "任意两颗比特均可直接纠缠，无需插入额外 SWAP 路由门。"
  },
  LINEAR_5Q: {
    name: "LINEAR_5Q",
    title: "一维线性链 (超导基础链)",
    numQubits: 5,
    edges: [[0,1],[1,2],[2,3],[3,4]],
    coords: [[0.1,0.5],[0.3,0.5],[0.5,0.5],[0.7,0.5],[0.9,0.5]],
    desc: "仅相邻编号比特物理耦合，跨距纠缠 (如 q0→q4) 需沿链逐跳插入 SWAP。"
  },
  RING_5Q: {
    name: "RING_5Q",
    title: "五比特超导环 (环形闭合)",
    numQubits: 5,
    edges: [[0,1],[1,2],[2,3],[3,4],[4,0]],
    coords: [[0.5,0.12],[0.88,0.4],[0.73,0.85],[0.27,0.85],[0.12,0.4]],
    desc: "首尾 q0-q4 相连成环，最大最短路径跳数缩短一半。"
  },
  STAR_5Q: {
    name: "STAR_5Q",
    title: "中心总线星型拓扑 (q2 枢纽)",
    numQubits: 5,
    edges: [[0,2],[1,2],[2,3],[2,4]],
    coords: [[0.18,0.2],[0.82,0.2],[0.5,0.5],[0.18,0.8],[0.82,0.8]],
    desc: "q[2] 作为中心谐振腔枢纽连接四周比特，任意非相邻比特仅需 1 次中转。"
  }
};

export function gateMatrix2x2(name, params = []) {
  const op = name.toLowerCase();
  const th = params[0] ?? 0;
  switch (op) {
    case "id":
    case "i":
      return [1, 0, 0, 0, 0, 0, 1, 0]; // [u00_r, u00_i, u01_r, u01_i, u10_r, u10_i, u11_r, u11_i]
    case "h":
      return [INV_SQRT2, 0, INV_SQRT2, 0, INV_SQRT2, 0, -INV_SQRT2, 0];
    case "x":
      return [0, 0, 1, 0, 1, 0, 0, 0];
    case "y":
      return [0, 0, 0, -1, 0, 1, 0, 0];
    case "z":
      return [1, 0, 0, 0, 0, 0, -1, 0];
    case "s":
      return [1, 0, 0, 0, 0, 0, 0, 1];
    case "sdg":
      return [1, 0, 0, 0, 0, 0, 0, -1];
    case "t":
      return [1, 0, 0, 0, 0, 0, INV_SQRT2, INV_SQRT2];
    case "tdg":
      return [1, 0, 0, 0, 0, 0, INV_SQRT2, -INV_SQRT2];
    case "sx":
      return [0.5, 0.5, 0.5, -0.5, 0.5, -0.5, 0.5, 0.5];
    case "rx": {
      const c = Math.cos(th / 2);
      const s = -Math.sin(th / 2);
      return [c, 0, 0, s, 0, s, c, 0];
    }
    case "ry": {
      const c = Math.cos(th / 2);
      const s = Math.sin(th / 2);
      return [c, 0, -s, 0, s, 0, c, 0];
    }
    case "rz": {
      const c = Math.cos(th / 2);
      const s = Math.sin(th / 2);
      return [c, -s, 0, 0, 0, 0, c, s];
    }
    case "p":
    case "u1":
      return [1, 0, 0, 0, 0, 0, Math.cos(th), Math.sin(th)];
    case "u3":
    case "u": {
      const phi = params[1] ?? 0;
      const lam = params[2] ?? 0;
      const c = Math.cos(th / 2);
      const s = Math.sin(th / 2);
      return [
        c, 0,
        -Math.cos(lam) * s, -Math.sin(lam) * s,
        Math.cos(phi) * s, Math.sin(phi) * s,
        Math.cos(phi + lam) * c, Math.sin(phi + lam) * c
      ];
    }
    default:
      throw new Error(`Unknown gate: ${name}`);
  }
}

export function createZeroState(numQubits) {
  const dim = 1 << numQubits;
  const re = new Float64Array(dim);
  const im = new Float64Array(dim);
  re[0] = 1.0;
  return { numQubits, re, im };
}

export function cloneState(state) {
  return {
    numQubits: state.numQubits,
    re: new Float64Array(state.re),
    im: new Float64Array(state.im),
  };
}

export function applyGateInPlace(state, op) {
  const dim = 1 << state.numQubits;
  const { re, im } = state;
  let ctrlMask = 0;
  for (const c of op.controls || []) ctrlMask |= (1 << c);

  const name = op.name.toLowerCase();
  if (name === "swap") {
    const [q1, q2] = op.targets;
    const m1 = 1 << q1;
    const m2 = 1 << q2;
    for (let i = 0; i < dim; i++) {
      if ((i & ctrlMask) !== ctrlMask) continue;
      if ((i & m1) === 0 && (i & m2) !== 0) {
        const j = (i | m1) & ~m2;
        const tr = re[i], ti = im[i];
        re[i] = re[j]; im[i] = im[j];
        re[j] = tr; im[j] = ti;
      }
    }
    return;
  }

  let baseGate = name;
  if (name === "cx" || name === "ccx") baseGate = "x";
  else if (name === "cz") baseGate = "z";
  else if (name === "cy") baseGate = "y";
  else if (name === "cp") baseGate = "p";

  const target = op.targets[0];
  const tMask = 1 << target;
  const [u00r, u00i, u01r, u01i, u10r, u10i, u11r, u11i] = gateMatrix2x2(baseGate, op.params || []);

  for (let i0 = 0; i0 < dim; i0++) {
    if ((i0 & tMask) !== 0) continue;
    if ((i0 & ctrlMask) !== ctrlMask) continue;
    const i1 = i0 | tMask;
    const a0r = re[i0], a0i = im[i0];
    const a1r = re[i1], a1i = im[i1];

    re[i0] = (u00r * a0r - u00i * a0i) + (u01r * a1r - u01i * a1i);
    im[i0] = (u00r * a0i + u00i * a0r) + (u01r * a1i + u01i * a1r);
    re[i1] = (u10r * a0r - u10i * a0i) + (u11r * a1r - u11i * a1i);
    im[i1] = (u10r * a0i + u10i * a0r) + (u11r * a1i + u11i * a1r);
  }
}

export function analyzeState(state) {
  const { numQubits, re, im } = state;
  const dim = 1 << numQubits;
  const basis = [];
  for (let idx = 0; idx < dim; idx++) {
    const r = re[idx];
    const i = im[idx];
    const prob = r * r + i * i;
    const phase = (prob > 1e-12) ? Math.atan2(i, r) : 0;
    basis.push({
      index: idx,
      bitstring: idx.toString(2).padStart(numQubits, "0"),
      re: r,
      im: i,
      prob,
      amplitude: Math.sqrt(prob),
      phase,
    });
  }

  const bloch = [];
  for (let q = 0; q < numQubits; q++) {
    const mask = 1 << q;
    let rho00 = 0, rho11 = 0, rho01r = 0, rho01i = 0;
    for (let idx = 0; idx < dim; idx++) {
      if ((idx & mask) === 0) {
        const i1 = idx | mask;
        const a0r = re[idx], a0i = im[idx];
        const a1r = re[i1], a1i = im[i1];
        rho00 += a0r * a0r + a0i * a0i;
        rho11 += a1r * a1r + a1i * a1i;
        // a0 * conj(a1)
        rho01r += a0r * a1r + a0i * a1i;
        rho01i += a0i * a1r - a0r * a1i;
      }
    }
    const x = 2 * rho01r;
    const y = -2 * rho01i;
    const z = rho00 - rho11;
    const purity = rho00 * rho00 + rho11 * rho11 + 2 * (rho01r * rho01r + rho01i * rho01i);
    bloch.push({ qubit: q, x, y, z, purity, p0: rho00, p1: rho11 });
  }

  return { numQubits, basis, bloch };
}

export function expectPauliState(state, pauliMap) {
  const { re, im } = state;
  const dim = re.length;
  let totalRe = 0;
  for (let idx = 0; idx < dim; idx++) {
    const ar = re[idx], ai = im[idx];
    if (ar === 0 && ai === 0) continue;
    let colIdx = idx;
    let pr = 1, pi = 0;
    for (const [qStr, pChar] of Object.entries(pauliMap)) {
      const q = Number(qStr);
      const bit = (idx >> q) & 1;
      const p = pChar.toUpperCase();
      if (p === "I") continue;
      if (p === "X") {
        colIdx ^= (1 << q);
      } else if (p === "Y") {
        colIdx ^= (1 << q);
        // multiply phase by (bit === 1 ? -i : +i)
        const s = bit === 1 ? -1 : 1;
        const npr = -s * pi;
        const npi = s * pr;
        pr = npr; pi = npi;
      } else if (p === "Z") {
        if (bit === 1) { pr = -pr; pi = -pi; }
      }
    }
    // conj(state[colIdx]) * (phase * state[idx])
    const br = pr * ar - pi * ai;
    const bi = pr * ai + pi * ar;
    totalRe += re[colIdx] * br + im[colIdx] * bi;
  }
  return totalRe;
}

export function simulateCircuitTimeline(numQubits, ops) {
  const state = createZeroState(numQubits);
  const snapshots = [{ step: 0, op: null, ...analyzeState(state), rawState: cloneState(state) }];
  ops.forEach((op, idx) => {
    applyGateInPlace(state, op);
    snapshots.push({
      step: idx + 1,
      op,
      ...analyzeState(state),
      rawState: cloneState(state),
    });
  });
  return snapshots;
}

export function stateFidelity(s1, s2) {
  let or = 0, oi = 0;
  for (let i = 0; i < s1.re.length; i++) {
    or += s1.re[i] * s2.re[i] + s1.im[i] * s2.im[i];
    oi += s1.re[i] * s2.im[i] - s1.im[i] * s2.re[i];
  }
  return or * or + oi * oi;
}

// ---- 混态密度矩阵与零噪声外推 ZNE (Density Matrix Kraus Simulator) ----
export function simulateNoisyDensityMatrix(numQubits, ops, noise = {}) {
  const dim = 1 << numQubits;
  const makeMat = () => ({
    re: Array.from({ length: dim }, () => new Float64Array(dim)),
    im: Array.from({ length: dim }, () => new Float64Array(dim)),
  });
  let rho = makeMat();
  rho.re[0][0] = 1.0;

  const dep1 = noise.depolarizing1q ?? 0;
  const dep2 = noise.depolarizing2q ?? 0;
  const ampDamp = noise.amplitudeDamping ?? 0;
  const phaseDamp = noise.phaseDamping ?? 0;

  const apply2x2KrausList = (cur, qubit, krausList) => {
    const acc = makeMat();
    const tMask = 1 << qubit;
    for (const [k00r, k00i, k01r, k01i, k10r, k10i, k11r, k11i] of krausList) {
      const tmp = makeMat();
      for (let r = 0; r < dim; r++) {
        tmp.re[r].set(cur.re[r]);
        tmp.im[r].set(cur.im[r]);
      }
      for (let i0 = 0; i0 < dim; i0++) {
        if ((i0 & tMask) !== 0) continue;
        const i1 = i0 | tMask;
        for (let c = 0; c < dim; c++) {
          const r0r = cur.re[i0][c], r0i = cur.im[i0][c];
          const r1r = cur.re[i1][c], r1i = cur.im[i1][c];
          tmp.re[i0][c] = (k00r * r0r - k00i * r0i) + (k01r * r1r - k01i * r1i);
          tmp.im[i0][c] = (k00r * r0i + k00i * r0r) + (k01r * r1i + k01i * r1r);
          tmp.re[i1][c] = (k10r * r0r - k10i * r0i) + (k11r * r1r - k11i * r1i);
          tmp.im[i1][c] = (k10r * r0i + k10i * r0r) + (k11r * r1i + k11i * r1r);
        }
      }
      for (let r = 0; r < dim; r++) {
        for (let c0 = 0; c0 < dim; c0++) {
          if ((c0 & tMask) !== 0) continue;
          const c1 = c0 | tMask;
          const v0r = tmp.re[r][c0], v0i = tmp.im[r][c0];
          const v1r = tmp.re[r][c1], v1i = tmp.im[r][c1];
          // multiply by conj(K)^T => c0 gets v0*conj(k00) + v1*conj(k01)
          acc.re[r][c0] += (v0r * k00r + v0i * k00i) + (v1r * k01r + v1i * k01i);
          acc.im[r][c0] += (v0i * k00r - v0r * k00i) + (v1i * k01r - v1r * k01i);
          acc.re[r][c1] += (v0r * k10r + v0i * k10i) + (v1r * k11r + v1i * k11i);
          acc.im[r][c1] += (v0i * k10r - v0r * k10i) + (v1i * k11r - v1r * k11i);
        }
      }
    }
    return acc;
  };

  const applyUnitary = (cur, op) => {
    let ctrlMask = 0;
    for (const c of op.controls || []) ctrlMask |= (1 << c);
    const name = op.name.toLowerCase();
    const tmp = makeMat();
    for (let r = 0; r < dim; r++) {
      tmp.re[r].set(cur.re[r]);
      tmp.im[r].set(cur.im[r]);
    }

    if (name === "swap") {
      const [q1, q2] = op.targets;
      const m1 = 1 << q1, m2 = 1 << q2;
      for (let i = 0; i < dim; i++) {
        if ((i & ctrlMask) !== ctrlMask) continue;
        if ((i & m1) === 0 && (i & m2) !== 0) {
          const j = (i | m1) & ~m2;
          const rr = tmp.re[i], ri = tmp.im[i];
          tmp.re[i] = tmp.re[j]; tmp.im[i] = tmp.im[j];
          tmp.re[j] = rr; tmp.im[j] = ri;
        }
      }
      for (let r = 0; r < dim; r++) {
        for (let i = 0; i < dim; i++) {
          if ((i & ctrlMask) !== ctrlMask) continue;
          if ((i & m1) === 0 && (i & m2) !== 0) {
            const j = (i | m1) & ~m2;
            const vr = tmp.re[r][i], vi = tmp.im[r][i];
            tmp.re[r][i] = tmp.re[r][j]; tmp.im[r][i] = tmp.im[r][j];
            tmp.re[r][j] = vr; tmp.im[r][j] = vi;
          }
        }
      }
      return tmp;
    }

    let baseGate = name;
    if (name === "cx" || name === "ccx") baseGate = "x";
    else if (name === "cz") baseGate = "z";
    else if (name === "cy") baseGate = "y";
    else if (name === "cp") baseGate = "p";
    const tMask = 1 << op.targets[0];
    const [u00r, u00i, u01r, u01i, u10r, u10i, u11r, u11i] = gateMatrix2x2(baseGate, op.params || []);

    for (let i0 = 0; i0 < dim; i0++) {
      if ((i0 & tMask) !== 0 || (i0 & ctrlMask) !== ctrlMask) continue;
      const i1 = i0 | tMask;
      for (let c = 0; c < dim; c++) {
        const a0r = cur.re[i0][c], a0i = cur.im[i0][c];
        const a1r = cur.re[i1][c], a1i = cur.im[i1][c];
        tmp.re[i0][c] = (u00r * a0r - u00i * a0i) + (u01r * a1r - u01i * a1i);
        tmp.im[i0][c] = (u00r * a0i + u00i * a0r) + (u01r * a1i + u01i * a1r);
        tmp.re[i1][c] = (u10r * a0r - u10i * a0i) + (u11r * a1r - u11i * a1i);
        tmp.im[i1][c] = (u10r * a0i + u10i * a0r) + (u11r * a1i + u11i * a1r);
      }
    }
    const out = makeMat();
    for (let r = 0; r < dim; r++) {
      out.re[r].set(tmp.re[r]);
      out.im[r].set(tmp.im[r]);
      for (let c0 = 0; c0 < dim; c0++) {
        if ((c0 & tMask) !== 0 || (c0 & ctrlMask) !== ctrlMask) continue;
        const c1 = c0 | tMask;
        const v0r = tmp.re[r][c0], v0i = tmp.im[r][c0];
        const v1r = tmp.re[r][c1], v1i = tmp.im[r][c1];
        out.re[r][c0] = (v0r * u00r + v0i * u00i) + (v1r * u01r + v1i * u01i);
        out.im[r][c0] = (v0i * u00r - v0r * u00i) + (v1i * u01r - v1r * u01i);
        out.re[r][c1] = (v0r * u10r + v0i * u10i) + (v1r * u11r + v1i * u11i);
        out.im[r][c1] = (v0i * u10r - v0r * u10i) + (v1i * u11r - v1r * u11i);
      }
    }
    return out;
  };

  for (const op of ops) {
    rho = applyUnitary(rho, op);
    const involved = [...(op.controls || []), ...op.targets];
    const pDep = Math.min(0.95, involved.length > 1 ? dep2 : dep1);
    if (pDep > 0) {
      const k0 = Math.sqrt(Math.max(0, 1 - 0.75 * pDep));
      const kp = Math.sqrt(pDep / 4);
      const depKraus = [
        [k0, 0, 0, 0, 0, 0, k0, 0],
        [0, 0, kp, 0, kp, 0, 0, 0],
        [0, 0, 0, -kp, 0, kp, 0, 0],
        [kp, 0, 0, 0, 0, 0, -kp, 0],
      ];
      for (const q of involved) rho = apply2x2KrausList(rho, q, depKraus);
    }
    if (ampDamp > 0) {
      const g = Math.min(0.95, ampDamp);
      const s1 = Math.sqrt(1 - g), sg = Math.sqrt(g);
      const adKraus = [
        [1, 0, 0, 0, 0, 0, s1, 0],
        [0, 0, sg, 0, 0, 0, 0, 0],
      ];
      for (const q of involved) rho = apply2x2KrausList(rho, q, adKraus);
    }
    if (phaseDamp > 0) {
      const l = Math.min(0.95, phaseDamp);
      const s1 = Math.sqrt(1 - l), sl = Math.sqrt(l);
      const pdKraus = [
        [1, 0, 0, 0, 0, 0, s1, 0],
        [0, 0, 0, 0, 0, 0, sl, 0],
      ];
      for (const q of involved) rho = apply2x2KrausList(rho, q, pdKraus);
    }
  }

  let purity = 0;
  for (let i = 0; i < dim; i++) {
    for (let j = 0; j < dim; j++) {
      purity += rho.re[i][j] ** 2 + rho.im[i][j] ** 2;
    }
  }

  const expectPauli = (pauliMap) => {
    let total = 0;
    for (let idx = 0; idx < dim; idx++) {
      let colIdx = idx, pr = 1, pi = 0;
      for (const [qStr, pChar] of Object.entries(pauliMap)) {
        const q = Number(qStr);
        const bit = (idx >> q) & 1;
        const p = pChar.toUpperCase();
        if (p === "X") colIdx ^= (1 << q);
        else if (p === "Y") {
          colIdx ^= (1 << q);
          const s = bit === 1 ? -1 : 1;
          const npr = -s * pi, npi = s * pr;
          pr = npr; pi = npi;
        } else if (p === "Z" && bit === 1) {
          pr = -pr; pi = -pi;
        }
      }
      total += rho.re[idx][colIdx] * pr - rho.im[idx][colIdx] * pi;
    }
    return total;
  };

  return { rho, purity, expectPauli };
}

// ---- OpenQASM 2.0 双向编译器与硬件拓扑路由器 ----
export function formatAngleQasm(rad) {
  const denoms = [1, 2, 3, 4, 6, 8];
  for (const d of denoms) {
    for (let n = -16; n <= 16; n++) {
      if (n === 0) {
        if (Math.abs(rad) < 1e-8) return "0";
        continue;
      }
      if (Math.abs(rad - (n * Math.PI) / d) < 1e-6) {
        const sign = n < 0 ? "-" : "";
        const an = Math.abs(n);
        const numStr = an === 1 ? "pi" : `${an}*pi`;
        return d === 1 ? `${sign}${numStr}` : `${sign}${numStr}/${d}`;
      }
    }
  }
  return Number(rad).toFixed(4);
}

export function exportOpenQasm2(numQubits, ops) {
  const lines = [
    "OPENQASM 2.0;",
    'include "qelib1.inc";',
    `qreg q[${numQubits}];`,
    ""
  ];
  for (const op of ops) {
    const n = op.name.toLowerCase();
    const ctrls = op.controls || [];
    if (n === "cx" || (n === "x" && ctrls.length === 1)) {
      lines.push(`cx q[${ctrls[0]}],q[${op.targets[0]}];`);
    } else if (n === "cz" || (n === "z" && ctrls.length === 1)) {
      lines.push(`cz q[${ctrls[0]}],q[${op.targets[0]}];`);
    } else if (n === "ccx" || (n === "x" && ctrls.length === 2)) {
      lines.push(`ccx q[${ctrls[0]}],q[${ctrls[1]}],q[${op.targets[0]}];`);
    } else if (n === "swap") {
      lines.push(`swap q[${op.targets[0]}],q[${op.targets[1]}];`);
    } else if (op.params && op.params.length > 0) {
      lines.push(`${n}(${op.params.map(formatAngleQasm).join(",")}) q[${op.targets[0]}];`);
    } else {
      lines.push(`${n} q[${op.targets[0]}];`);
    }
  }
  return lines.join("\n");
}

function parseAngleToken(expr) {
  const s = expr.replace(/\s+/g, "").replace(/pi/gi, String(Math.PI));
  if (!/^[0-9.+\-*/()]+$/.test(s)) {
    throw new Error(`非法角度表达式: ${expr}`);
  }
  return Function(`"use strict"; return (${s});`)();
}

export function parseOpenQasm2(source) {
  const stripped = source
    .split(/\r?\n/)
    .map((l) => l.split("//")[0].trim())
    .filter(Boolean)
    .join(" ");
  const stmts = stripped.split(";").map((s) => s.trim()).filter(Boolean);
  let numQubits = 3;
  let reg = "q";
  const ops = [];

  for (const stmt of stmts) {
    if (/^OPENQASM/i.test(stmt) || /^include\b/i.test(stmt) || /^creg\b/i.test(stmt)) continue;
    if (/^barrier\b/i.test(stmt) || /^measure\b/i.test(stmt)) continue;
    const mQreg = stmt.match(/^qreg\s+([a-zA-Z_]\w*)\[(\d+)\]$/);
    if (mQreg) {
      reg = mQreg[1];
      numQubits = Math.max(1, Math.min(8, Number(mQreg[2])));
      continue;
    }
    const mInstr = stmt.match(/^([a-zA-Z_]\w*)(?:\(([^)]*)\))?\s+(.+)$/);
    if (!mInstr) throw new Error(`无法解析指令: ${stmt}`);
    const g = mInstr[1].toLowerCase();
    const params = mInstr[2] ? mInstr[2].split(",").map(parseAngleToken) : [];
    const qMatches = [...mInstr[3].matchAll(new RegExp(`${reg}\\[(\\d+)\\]`, "g"))].map((m) => Number(m[1]));

    if (g === "cx") ops.push({ name: "cx", controls: [qMatches[0]], targets: [qMatches[1]], params: [] });
    else if (g === "cz") ops.push({ name: "cz", controls: [qMatches[0]], targets: [qMatches[1]], params: [] });
    else if (g === "ccx") ops.push({ name: "ccx", controls: [qMatches[0], qMatches[1]], targets: [qMatches[2]], params: [] });
    else if (g === "swap") ops.push({ name: "swap", controls: [], targets: [qMatches[0], qMatches[1]], params: [] });
    else ops.push({ name: g, controls: [], targets: [qMatches[0]], params });
  }
  return { numQubits, ops };
}

export function circuitDepth(numQubits, ops) {
  const layers = new Array(numQubits).fill(0);
  for (const op of ops) {
    const qs = [...(op.controls || []), ...op.targets];
    const maxL = Math.max(...qs.map((q) => layers[q] ?? 0)) + 1;
    for (const q of qs) layers[q] = maxL;
  }
  return Math.max(0, ...layers);
}

function shortestTopologyPath(topology, src, dst) {
  if (src === dst) return [src];
  const adj = Array.from({ length: topology.numQubits }, () => []);
  for (const [u, v] of topology.edges) {
    adj[u].push(v);
    adj[v].push(u);
  }
  const queue = [[src]];
  const visited = new Set([src]);
  while (queue.length > 0) {
    const path = queue.shift();
    const cur = path[path.length - 1];
    for (const nxt of adj[cur].sort((a, b) => a - b)) {
      if (nxt === dst) return [...path, nxt];
      if (!visited.has(nxt)) {
        visited.add(nxt);
        queue.push([...path, nxt]);
      }
    }
  }
  throw new Error(`拓扑不连通: ${src} -> ${dst}`);
}

export function transpileCircuitToTopology(numQubits, ops, topologyKey) {
  const topology = CHIP_TOPOLOGIES[topologyKey] || CHIP_TOPOLOGIES.LINEAR_5Q;
  const isAdjacent = (u, v) => topology.edges.some(([a, b]) => (a === u && b === v) || (a === v && b === u));

  // Step 1: 分解多比特门为单比特门 + CNOT
  const decomposed = [];
  for (const op of ops) {
    const g = op.name.toLowerCase();
    if (g === "ccx") {
      const [c1, c2] = op.controls;
      const t = op.targets[0];
      decomposed.push(
        { name: "h", controls: [], targets: [t], params: [] },
        { name: "cx", controls: [c2], targets: [t], params: [] },
        { name: "tdg", controls: [], targets: [t], params: [] },
        { name: "cx", controls: [c1], targets: [t], params: [] },
        { name: "t", controls: [], targets: [t], params: [] },
        { name: "cx", controls: [c2], targets: [t], params: [] },
        { name: "tdg", controls: [], targets: [t], params: [] },
        { name: "cx", controls: [c1], targets: [t], params: [] },
        { name: "t", controls: [], targets: [c2], params: [] },
        { name: "t", controls: [], targets: [t], params: [] },
        { name: "h", controls: [], targets: [t], params: [] },
        { name: "cx", controls: [c1], targets: [c2], params: [] },
        { name: "t", controls: [], targets: [c1], params: [] },
        { name: "tdg", controls: [], targets: [c2], params: [] },
        { name: "cx", controls: [c1], targets: [c2], params: [] }
      );
    } else if (g === "cz") {
      const c = op.controls[0], t = op.targets[0];
      decomposed.push(
        { name: "h", controls: [], targets: [t], params: [] },
        { name: "cx", controls: [c], targets: [t], params: [] },
        { name: "h", controls: [], targets: [t], params: [] }
      );
    } else {
      decomposed.push(op);
    }
  }

  const log2phys = Array.from({ length: numQubits }, (_, i) => i);
  const phys2log = Array.from({ length: numQubits }, (_, i) => i);
  const routedOps = [];
  let insertedSwaps = 0;

  const emitPhysicalSwap = (p1, p2) => {
    routedOps.push(
      { name: "cx", controls: [p1], targets: [p2], params: [], routedSwap: true },
      { name: "cx", controls: [p2], targets: [p1], params: [], routedSwap: true },
      { name: "cx", controls: [p1], targets: [p2], params: [], routedSwap: true }
    );
    const l1 = phys2log[p1];
    const l2 = phys2log[p2];
    phys2log[p1] = l2;
    phys2log[p2] = l1;
    if (l1 !== undefined) log2phys[l1] = p2;
    if (l2 !== undefined) log2phys[l2] = p1;
    insertedSwaps++;
  };

  for (const op of decomposed) {
    if (op.name.toLowerCase() === "swap") {
      const [l1, l2] = op.targets;
      const path = shortestTopologyPath(topology, log2phys[l1], log2phys[l2]);
      for (let i = 0; i < path.length - 1; i++) emitPhysicalSwap(path[i], path[i + 1]);
      for (let i = path.length - 3; i >= 0; i--) emitPhysicalSwap(path[i], path[i + 1]);
    } else if (op.controls && op.controls.length > 0) {
      const lc = op.controls[0], lt = op.targets[0];
      let pc = log2phys[lc], pt = log2phys[lt];
      if (!isAdjacent(pc, pt)) {
        const path = shortestTopologyPath(topology, pc, pt);
        for (let i = 0; i < path.length - 2; i++) emitPhysicalSwap(path[i], path[i + 1]);
        pc = log2phys[lc];
        pt = log2phys[lt];
      }
      routedOps.push({ name: op.name, controls: [pc], targets: [pt], params: op.params || [] });
    } else {
      const pt = log2phys[op.targets[0]];
      routedOps.push({ name: op.name, controls: [], targets: [pt], params: op.params || [] });
    }
  }

  for (let lq = 0; lq < numQubits; lq++) {
    while (log2phys[lq] !== lq) {
      const path = shortestTopologyPath(topology, log2phys[lq], lq);
      emitPhysicalSwap(path[0], path[1]);
    }
  }

  return {
    topology,
    routedOps,
    insertedSwaps,
    originalDepth: circuitDepth(numQubits, ops),
    routedDepth: circuitDepth(numQubits, routedOps),
    originalGateCount: ops.length,
    routedGateCount: routedOps.length,
  };
}
