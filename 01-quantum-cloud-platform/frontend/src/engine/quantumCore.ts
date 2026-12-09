import { BasisEntry, BlochCoord, CircuitOp, CircuitSnapshot, GateType } from "../types/cloud";

export interface GateSpec {
  type: GateType;
  label: string;
  category: "single" | "rotation" | "multi";
  description: string;
  arity: number;
  hasAngle?: boolean;
}

export const GATE_SPECS: GateSpec[] = [
  { type: "h", label: "H", category: "single", description: "Hadamard 叠加门", arity: 1 },
  { type: "x", label: "X", category: "single", description: "泡利-X 比特翻转门", arity: 1 },
  { type: "y", label: "Y", category: "single", description: "泡利-Y 旋转门", arity: 1 },
  { type: "z", label: "Z", category: "single", description: "泡利-Z 相位翻转门", arity: 1 },
  { type: "s", label: "S", category: "single", description: "S 相位门 (+pi/2)", arity: 1 },
  { type: "t", label: "T", category: "single", description: "非 Clifford T 门 (+pi/4)", arity: 1 },
  { type: "sx", label: "SX", category: "single", description: "超导原生 sqrt(X) 门", arity: 1 },
  { type: "rx", label: "RX", category: "rotation", description: "RX(theta) 连续 X 轴旋转", arity: 1, hasAngle: true },
  { type: "ry", label: "RY", category: "rotation", description: "RY(theta) 连续 Y 轴旋转", arity: 1, hasAngle: true },
  { type: "rz", label: "RZ", category: "rotation", description: "RZ(theta) 零耗时虚拟 Z 旋转", arity: 1, hasAngle: true },
  { type: "cx", label: "CX", category: "multi", description: "受控非门 (CNOT 纠缠门)", arity: 2 },
  { type: "cz", label: "CZ", category: "multi", description: "受控相位门 (CZ 纠缠门)", arity: 2 },
  { type: "swap", label: "SWAP", category: "multi", description: "双比特态交换门", arity: 2 },
  { type: "ccx", label: "CCX", category: "multi", description: "Toffoli 双控非门", arity: 3 },
];

const INV_SQRT2 = Math.SQRT1_2;

export function makeOpId(): string {
  return `op_${Math.random().toString(36).slice(2, 9)}`;
}

export function gateMatrix2x2(name: string, params: number[] = []): number[] {
  const th = params[0] ?? Math.PI / 3;
  switch (name.toLowerCase()) {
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
    case "t":
      return [1, 0, 0, 0, 0, 0, INV_SQRT2, INV_SQRT2];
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
    default:
      return [1, 0, 0, 0, 0, 0, 1, 0];
  }
}

export function applyOpToState(
  numQubits: number,
  re: Float64Array,
  im: Float64Array,
  op: CircuitOp
): void {
  const dim = 1 << numQubits;
  let ctrlMask = 0;
  for (const c of op.controls) {
    if (c >= 0 && c < numQubits) ctrlMask |= 1 << c;
  }

  if (op.name === "swap") {
    const [q1, q2] = op.targets;
    if (q1 === undefined || q2 === undefined || q1 >= numQubits || q2 >= numQubits) return;
    const m1 = 1 << q1;
    const m2 = 1 << q2;
    for (let i = 0; i < dim; i++) {
      if ((i & ctrlMask) !== ctrlMask) continue;
      if ((i & m1) === 0 && (i & m2) !== 0) {
        const j = (i | m1) & ~m2;
        const tr = re[i];
        const ti = im[i];
        re[i] = re[j];
        im[i] = im[j];
        re[j] = tr;
        im[j] = ti;
      }
    }
    return;
  }

  let base: string = op.name;
  if (op.name === "cx" || op.name === "ccx") base = "x";
  else if (op.name === "cz") base = "z";

  const target = op.targets[0];
  if (target === undefined || target < 0 || target >= numQubits) return;
  const tMask = 1 << target;
  const [u00r, u00i, u01r, u01i, u10r, u10i, u11r, u11i] = gateMatrix2x2(base, op.params);

  for (let i0 = 0; i0 < dim; i0++) {
    if ((i0 & tMask) !== 0 || (i0 & ctrlMask) !== ctrlMask) continue;
    const i1 = i0 | tMask;
    const a0r = re[i0];
    const a0i = im[i0];
    const a1r = re[i1];
    const a1i = im[i1];

    re[i0] = u00r * a0r - u00i * a0i + (u01r * a1r - u01i * a1i);
    im[i0] = u00r * a0i + u00i * a0r + (u01r * a1i + u01i * a1r);
    re[i1] = u10r * a0r - u10i * a0i + (u11r * a1r - u11i * a1i);
    im[i1] = u10r * a0i + u10i * a0r + (u11r * a1i + u11i * a1r);
  }
}

export function extractSnapshot(
  numQubits: number,
  re: Float64Array,
  im: Float64Array,
  step: number,
  op: CircuitOp | null
): CircuitSnapshot {
  const dim = 1 << numQubits;
  const basis: BasisEntry[] = [];
  for (let i = 0; i < dim; i++) {
    const r = re[i];
    const imv = im[i];
    const prob = r * r + imv * imv;
    basis.push({
      index: i,
      bitstring: i.toString(2).padStart(numQubits, "0"),
      re: r,
      im: imv,
      prob,
      amplitude: Math.sqrt(prob),
      phase: prob > 1e-10 ? Math.atan2(imv, r) : 0,
    });
  }

  const bloch: BlochCoord[] = [];
  for (let q = 0; q < numQubits; q++) {
    const mask = 1 << q;
    let rho00 = 0;
    let rho11 = 0;
    let rho01r = 0;
    let rho01i = 0;
    for (let idx = 0; idx < dim; idx++) {
      if ((idx & mask) === 0) {
        const i1 = idx | mask;
        const a0r = re[idx];
        const a0i = im[idx];
        const a1r = re[i1];
        const a1i = im[i1];
        rho00 += a0r * a0r + a0i * a0i;
        rho11 += a1r * a1r + a1i * a1i;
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
  return { step, op, basis, bloch };
}

export function simulateCircuitTimeline(numQubits: number, ops: CircuitOp[]): CircuitSnapshot[] {
  const safeQ = Math.max(1, Math.min(8, numQubits));
  const dim = 1 << safeQ;
  const re = new Float64Array(dim);
  const im = new Float64Array(dim);
  re[0] = 1.0;

  const timeline: CircuitSnapshot[] = [extractSnapshot(safeQ, re, im, 0, null)];
  ops.forEach((op, idx) => {
    applyOpToState(safeQ, re, im, op);
    timeline.push(extractSnapshot(safeQ, re, im, idx + 1, op));
  });
  return timeline;
}

function formatAngle(rad: number): string {
  const ratio = rad / Math.PI;
  if (Math.abs(ratio - 0.5) < 1e-4) return "pi/2";
  if (Math.abs(ratio + 0.5) < 1e-4) return "-pi/2";
  if (Math.abs(ratio - 0.25) < 1e-4) return "pi/4";
  if (Math.abs(ratio - 1 / 3) < 1e-4) return "pi/3";
  if (Math.abs(ratio - 1) < 1e-4) return "pi";
  return rad.toFixed(4);
}

export function opsToOpenQasm2(numQubits: number, ops: CircuitOp[]): string {
  const lines = ["OPENQASM 2.0;", 'include "qelib1.inc";', `qreg q[${numQubits}];`, ""];
  for (const op of ops) {
    if (op.name === "cx") lines.push(`cx q[${op.controls[0]}], q[${op.targets[0]}];`);
    else if (op.name === "cz") lines.push(`cz q[${op.controls[0]}], q[${op.targets[0]}];`);
    else if (op.name === "ccx") lines.push(`ccx q[${op.controls[0]}], q[${op.controls[1]}], q[${op.targets[0]}];`);
    else if (op.name === "swap") lines.push(`swap q[${op.targets[0]}], q[${op.targets[1]}];`);
    else if (op.params.length > 0) lines.push(`${op.name}(${formatAngle(op.params[0])}) q[${op.targets[0]}];`);
    else lines.push(`${op.name} q[${op.targets[0]}];`);
  }
  return lines.join("\n");
}

export function opsToOpenQasm3(numQubits: number, ops: CircuitOp[]): string {
  const lines = ["OPENQASM 3.0;", 'include "stdgates.inc";', `qubit[${numQubits}] q;`, `bit[${numQubits}] c;`, ""];
  for (const op of ops) {
    if (op.name === "cx") lines.push(`cx q[${op.controls[0]}], q[${op.targets[0]}];`);
    else if (op.name === "cz") lines.push(`cz q[${op.controls[0]}], q[${op.targets[0]}];`);
    else if (op.name === "ccx") lines.push(`ccx q[${op.controls[0]}], q[${op.controls[1]}], q[${op.targets[0]}];`);
    else if (op.name === "swap") lines.push(`swap q[${op.targets[0]}], q[${op.targets[1]}];`);
    else if (op.params.length > 0) lines.push(`${op.name}(${formatAngle(op.params[0])}) q[${op.targets[0]}];`);
    else lines.push(`${op.name} q[${op.targets[0]}];`);
  }
  lines.push("");
  for (let i = 0; i < numQubits; i++) {
    lines.push(`c[${i}] = measure q[${i}];`);
  }
  return lines.join("\n");
}

export function opsToQiskitPython(numQubits: number, ops: CircuitOp[], circuitName = "qv_circuit"): string {
  const lines = [
    "from qiskit import QuantumCircuit",
    "import numpy as np",
    "",
    `qc = QuantumCircuit(${numQubits}, name="${circuitName}")`,
  ];
  for (const op of ops) {
    if (op.name === "cx") lines.push(`qc.cx(${op.controls[0]}, ${op.targets[0]})`);
    else if (op.name === "cz") lines.push(`qc.cz(${op.controls[0]}, ${op.targets[0]})`);
    else if (op.name === "ccx") lines.push(`qc.ccx(${op.controls[0]}, ${op.controls[1]}, ${op.targets[0]})`);
    else if (op.name === "swap") lines.push(`qc.swap(${op.targets[0]}, ${op.targets[1]})`);
    else if (op.params.length > 0) lines.push(`qc.${op.name}(${op.params[0].toFixed(6)}, ${op.targets[0]})`);
    else lines.push(`qc.${op.name}(${op.targets[0]})`);
  }
  lines.push("qc.measure_all()");
  return lines.join("\n");
}

function evalSimpleAngle(expr: string): number {
  const cleaned = expr.replace(/\s+/g, "").toLowerCase().replace(/pi/g, String(Math.PI));
  if (!/^[0-9.+\-*/()e]+$/.test(cleaned)) {
    throw new Error(`Invalid angle expression: ${expr}`);
  }
  // Safe arithmetic parser without eval/Function
  const tokens = cleaned.match(/(\d+\.?\d*(?:e[+-]?\d+)?|\.\d+|[+\-*/()])/g) ?? [];
  let pos = 0;
  const parseExpr = (): number => {
    let left = parseTerm();
    while (pos < tokens.length && (tokens[pos] === "+" || tokens[pos] === "-")) {
      const op = tokens[pos++];
      const right = parseTerm();
      left = op === "+" ? left + right : left - right;
    }
    return left;
  };
  const parseTerm = (): number => {
    let left = parseFactor();
    while (pos < tokens.length && (tokens[pos] === "*" || tokens[pos] === "/")) {
      const op = tokens[pos++];
      const right = parseFactor();
      left = op === "*" ? left * right : left / (right === 0 ? 1 : right);
    }
    return left;
  };
  const parseFactor = (): number => {
    if (tokens[pos] === "-") {
      pos++;
      return -parseFactor();
    }
    if (tokens[pos] === "+") {
      pos++;
      return parseFactor();
    }
    if (tokens[pos] === "(") {
      pos++;
      const val = parseExpr();
      if (tokens[pos] === ")") pos++;
      return val;
    }
    const num = Number(tokens[pos++]);
    if (Number.isNaN(num)) throw new Error(`Invalid token in angle: ${expr}`);
    return num;
  };
  return parseExpr();
}

export function openQasmToOps(source: string): { numQubits: number; ops: CircuitOp[] } {
  const clean = source
    .split(/\r?\n/)
    .map((line) => line.split("//")[0].trim())
    .filter(Boolean)
    .join(" ");
  const stmts = clean
    .split(";")
    .map((s) => s.trim())
    .filter(Boolean);

  let numQubits = 4;
  let reg = "q";
  const ops: CircuitOp[] = [];
  const validGates = new Set(GATE_SPECS.map((g) => g.type));

  for (const st of stmts) {
    if (/^(OPENQASM|include|creg|bit|barrier|measure|reset)\b/i.test(st)) continue;
    if (/^c\[\d+\]\s*=\s*measure/i.test(st)) continue;

    const mq2 = st.match(/^qreg\s+([a-zA-Z_]\w*)\[(\d+)\]$/);
    if (mq2) {
      reg = mq2[1];
      numQubits = Math.max(1, Math.min(8, Number(mq2[2])));
      continue;
    }
    const mq3 = st.match(/^qubit\[(\d+)\]\s+([a-zA-Z_]\w*)$/);
    if (mq3) {
      numQubits = Math.max(1, Math.min(8, Number(mq3[1])));
      reg = mq3[2];
      continue;
    }

    const mi = st.match(/^([a-zA-Z_]\w*)(?:\(([^)]*)\))?\s+(.+)$/);
    if (!mi) throw new Error(`Unrecognized statement: ${st}`);
    const g = mi[1].toLowerCase() as GateType;
    if (!validGates.has(g)) continue;

    const params = mi[2] ? mi[2].split(",").map(evalSimpleAngle) : [];
    const qs = [...mi[3].matchAll(new RegExp(`${reg}\\[(\\d+)\\]`, "g"))].map((m) => Number(m[1]));
    if (qs.length === 0) continue;

    if ((g === "cx" || g === "cz") && qs.length >= 2) {
      ops.push({ id: makeOpId(), name: g, controls: [qs[0]], targets: [qs[1]], params: [] });
    } else if (g === "ccx" && qs.length >= 3) {
      ops.push({ id: makeOpId(), name: "ccx", controls: [qs[0], qs[1]], targets: [qs[2]], params: [] });
    } else if (g === "swap" && qs.length >= 2) {
      ops.push({ id: makeOpId(), name: "swap", controls: [], targets: [qs[0], qs[1]], params: [] });
    } else {
      ops.push({ id: makeOpId(), name: g, controls: [], targets: [qs[0]], params });
    }
  }
  return { numQubits, ops };
}
