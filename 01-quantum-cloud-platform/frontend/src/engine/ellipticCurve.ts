/**
 * QuantumVista Studio v9.0 — exact affine elliptic-curve arithmetic over small prime fields F_p.
 *
 * Used by the cryptanalysis workspace for lattice rendering / discrete-log lookup and by the
 * in-browser exact fallback simulator. Toy-sized curves only (p < 256): this is an educational,
 * defensive simulation and has no capability against real 256-bit secp256k1 keys.
 */

export type AffinePoint = { x: number; y: number } | null; // null === point at infinity O

export interface CurveParams {
  p: number;
  a: number;
  b: number;
}

export interface CurvePreset extends CurveParams {
  id: string;
  label: string;
  note: string;
  gx: number;
  gy: number;
  /** order of G (pre-verified offline) */
  r: number;
  secret_d: number;
  register_bits: number;
}

export const CURVE_PRESETS: CurvePreset[] = [
  {
    id: "secp256k1_f11",
    label: "y² ≡ x³ + 7 (mod 11) · secp256k1 同族",
    note: "#E = 12，G = (7, 8) 阶 r = 12，r ∤ 2^m 需取整近似",
    p: 11, a: 0, b: 7, gx: 7, gy: 8, r: 12, secret_d: 5, register_bits: 4,
  },
  {
    id: "secp256k1_f13",
    label: "y² ≡ x³ + 7 (mod 13) · 素数阶 7",
    note: "#E = 7 素数阶，余因子 h = 1，G = (7, 5)",
    p: 13, a: 0, b: 7, gx: 7, gy: 5, r: 7, secret_d: 3, register_bits: 4,
  },
  {
    id: "secp256k1_f23_r8",
    label: "y² ≡ x³ + 7 (mod 23) · 子群 r = 8",
    note: "#E = 24，G = (6, 4) 阶 8 整除 2^m，干涉脊线精确无泄漏",
    p: 23, a: 0, b: 7, gx: 6, gy: 4, r: 8, secret_d: 5, register_bits: 4,
  },
  {
    id: "secp256k1_f43",
    label: "y² ≡ x³ + 7 (mod 43) · 素数阶 31",
    note: "#E = 31 素数阶 (h = 1，与真实 secp256k1 结构一致)，G = (2, 12)",
    p: 43, a: 0, b: 7, gx: 2, gy: 12, r: 31, secret_d: 17, register_bits: 5,
  },
  {
    id: "weierstrass_f31_r16",
    label: "y² ≡ x³ + 2x + 3 (mod 31) · r = 16",
    note: "#E = 32，G = (3, 6) 阶 16 = 2^4，精确 2D QFT 对照组",
    p: 31, a: 2, b: 3, gx: 3, gy: 6, r: 16, secret_d: 11, register_bits: 4,
  },
];

export function mod(n: number, p: number): number {
  const r = n % p;
  return r < 0 ? r + p : r;
}

export function modInv(a: number, m: number): number | null {
  let [oldR, r] = [mod(a, m), m];
  let [oldS, s] = [1, 0];
  while (r !== 0) {
    const q = Math.floor(oldR / r);
    [oldR, r] = [r, oldR - q * r];
    [oldS, s] = [s, oldS - q * s];
  }
  if (oldR !== 1) return null;
  return mod(oldS, m);
}

export function gcd(a: number, b: number): number {
  let x = Math.abs(a);
  let y = Math.abs(b);
  while (y) [x, y] = [y, x % y];
  return x;
}

export function isPrime(n: number): boolean {
  if (!Number.isInteger(n) || n < 2) return false;
  for (let i = 2; i * i <= n; i++) if (n % i === 0) return false;
  return true;
}

export function isSingular(c: CurveParams): boolean {
  return mod(4 * c.a ** 3 + 27 * c.b ** 2, c.p) === 0;
}

export function isOnCurve(c: CurveParams, P: AffinePoint): boolean {
  if (P === null) return true;
  return mod(P.y * P.y - (P.x ** 3 + c.a * P.x + c.b), c.p) === 0;
}

export function pointEq(P: AffinePoint, Q: AffinePoint): boolean {
  if (P === null || Q === null) return P === Q;
  return P.x === Q.x && P.y === Q.y;
}

export function ecAdd(c: CurveParams, P: AffinePoint, Q: AffinePoint): AffinePoint {
  if (P === null) return Q;
  if (Q === null) return P;
  const { p, a } = c;
  if (P.x === Q.x && mod(P.y + Q.y, p) === 0) return null;
  let lambda: number;
  if (P.x === Q.x && P.y === Q.y) {
    const inv = modInv(2 * P.y, p);
    if (inv === null) return null;
    lambda = mod((3 * P.x * P.x + a) * inv, p);
  } else {
    const inv = modInv(Q.x - P.x, p);
    if (inv === null) return null;
    lambda = mod((Q.y - P.y) * inv, p);
  }
  const x3 = mod(lambda * lambda - P.x - Q.x, p);
  const y3 = mod(lambda * (P.x - x3) - P.y, p);
  return { x: x3, y: y3 };
}

export function ecMul(c: CurveParams, k: number, P: AffinePoint): AffinePoint {
  let result: AffinePoint = null;
  let addend = P;
  let n = Math.max(0, Math.floor(k));
  while (n > 0) {
    if (n & 1) result = ecAdd(c, result, addend);
    addend = ecAdd(c, addend, addend);
    n >>= 1;
  }
  return result;
}

export function enumerateCurvePoints(c: CurveParams): Array<{ x: number; y: number }> {
  const out: Array<{ x: number; y: number }> = [];
  const sqrtTable = new Map<number, number[]>();
  for (let y = 0; y < c.p; y++) {
    const s = mod(y * y, c.p);
    const list = sqrtTable.get(s);
    if (list) list.push(y);
    else sqrtTable.set(s, [y]);
  }
  for (let x = 0; x < c.p; x++) {
    const rhs = mod(x ** 3 + c.a * x + c.b, c.p);
    (sqrtTable.get(rhs) ?? []).forEach((y) => out.push({ x, y }));
  }
  return out;
}

/** Returns [O, G, 2G, ..., (r-1)G]; the length equals ord(G). */
export function cyclicSubgroup(c: CurveParams, G: AffinePoint, limit = 4096): AffinePoint[] {
  const out: AffinePoint[] = [null];
  if (G === null) return out;
  let R: AffinePoint = G;
  while (R !== null && out.length < limit) {
    out.push(R);
    R = ecAdd(c, R, G);
  }
  return out;
}

export function pointKey(P: AffinePoint): string {
  return P === null ? "O" : `${P.x},${P.y}`;
}

export function formatPoint(P: AffinePoint | { x: number | null; y: number | null } | null | undefined): string {
  if (!P || P.x === null || P.y === null) return "O (无穷远点)";
  return `(${P.x}, ${P.y})`;
}
