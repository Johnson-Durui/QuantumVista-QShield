// Learning with errors, small enough to run here, and the two ways to attack it that are easy
// to understand: elimination (works only without errors) and trying every secret.
// Node runs the same code in scripts/test_site.mjs.
import { mulberry } from './pattern.mjs';

export const Q = 3329; // ML-KEM's modulus, a prime

/** Centred binomial with eta = 2, as ML-KEM samples its secrets and errors: -2..2 with weights 1, 4, 6, 4, 1. */
const cbd = (rnd) => { const b = (rnd() * 16) | 0; return (b & 1) + ((b >> 1) & 1) - ((b >> 2) & 1) - ((b >> 3) & 1); };

/** A random system t = A s + e (mod Q) with n unknowns and n equations. */
export function system(n, noise, seed) {
  const rnd = mulberry(seed);
  const A = new Int32Array(n * n), s = new Int32Array(n), e = new Int32Array(n), t = new Int32Array(n);
  for (let i = 0; i < n * n; i++) A[i] = (rnd() * Q) | 0;
  for (let j = 0; j < n; j++) s[j] = cbd(rnd);
  for (let i = 0; i < n; i++) e[i] = noise ? cbd(rnd) : 0;
  for (let i = 0; i < n; i++) {
    let acc = 0;
    for (let j = 0; j < n; j++) acc = (acc + A[i * n + j] * s[j]) % Q;
    t[i] = (((acc + e[i]) % Q) + Q) % Q;
  }
  return { A, s, e, t };
}

const inverses = (() => { const inv = new Int32Array(Q); inv[1] = 1; for (let i = 2; i < Q; i++) inv[i] = Q - Math.floor(Q / i) * inv[Q % i] % Q; return inv; })();

/** Gaussian elimination modulo Q. Returns the solution, or null if A is singular. */
export function solve(A, t, n) {
  const w = n + 1, M = new Int32Array(n * w);
  for (let i = 0; i < n; i++) { M.set(A.subarray(i * n, i * n + n), i * w); M[i * w + n] = t[i]; }
  for (let c = 0; c < n; c++) {
    let p = c;
    while (p < n && M[p * w + c] === 0) p++;
    if (p === n) return null;
    if (p !== c) for (let k = c; k < w; k++) { const x = M[c * w + k]; M[c * w + k] = M[p * w + k]; M[p * w + k] = x; }
    const iv = inverses[M[c * w + c]], rc = c * w;
    for (let k = c; k < w; k++) M[rc + k] = (M[rc + k] * iv) % Q;
    for (let i = 0; i < n; i++) {
      if (i === c) continue;
      const f = M[i * w + c];
      if (!f) continue;
      const ri = i * w;
      for (let k = c; k < w; k++) { const v = M[ri + k] - ((f * M[rc + k]) % Q); M[ri + k] = v < 0 ? v + Q : v; }
    }
  }
  const x = new Int32Array(n);
  for (let i = 0; i < n; i++) { const v = M[i * w + n]; x[i] = v > Q / 2 ? v - Q : v; }
  return x;
}

export const lwe = {
  eliminate(n, noise, seed = 1) {
    for (let k = 0; ; k++) {
      const { A, s, t } = system(n, noise, seed + 7919 * k);
      const t0 = performance.now();
      const x = solve(A, t, n);
      const ms = performance.now() - t0;
      if (!x) continue;
      const right = new Uint8Array(n);
      let ok = 0;
      for (let j = 0; j < n; j++) if (x[j] === s[j]) { right[j] = 1; ok++; }
      return { n, ok, ms, right, s: Array.from(s.slice(0, 8)), x: Array.from(x.slice(0, 8)) };
    }
  },

  /** Try all 5^n secrets with every number in -2..2; count those that leave every equation off by at most 2. */
  brute(n, seed = 1, progress = null) {
    const { A, s, t } = system(n, true, seed);
    const digit = new Int32Array(n).fill(-2);
    const tries = 5 ** n;
    const t0 = performance.now();
    // residual of equation 0 without the term of unknown 0: c = t0 - sum_{j>0} a_0j s_j
    let c = t[0];
    for (let j = 1; j < n; j++) c = (((c - A[j] * digit[j]) % Q) + Q) % Q;
    const a0 = A[0], m0 = [-2, -1, 0, 1, 2].map((v) => (((a0 * v) % Q) + Q) % Q);
    let found = 0, foundRight = false, done = 0, nextNote = 1 << 24;
    const full = () => { // the remaining equations, from scratch (rare: 5 in 3,329 candidates get here)
      for (let i = 1; i < n; i++) {
        let acc = t[i];
        for (let j = 0; j < n; j++) acc = (acc - A[i * n + j] * digit[j]) % Q;
        acc = ((acc % Q) + Q) % Q;
        if (acc > 2 && acc < Q - 2) return false;
      }
      return true;
    };
    for (;;) {
      for (let v = 0; v < 5; v++) {
        let r = c - m0[v];
        if (r < 0) r += Q;
        if (r <= 2 || r >= Q - 2) {
          digit[0] = v - 2;
          if (full()) { found++; let same = true; for (let j = 0; j < n; j++) same &&= digit[j] === s[j]; foundRight ||= same; }
        }
      }
      done += 5;
      if (progress && done >= nextNote) { progress(done, performance.now() - t0); nextNote += 1 << 24; }
      let j = 1;
      for (; j < n; j++) { // odometer over unknowns 1..n-1, keeping c up to date
        const a = A[j];
        if (digit[j] < 2) { digit[j]++; c -= a; if (c < 0) c += Q; break; }
        digit[j] = -2; c = (c + 4 * a) % Q;
      }
      if (j === n) break;
    }
    return { n, tries, ms: performance.now() - t0, found, right: foundRight };
  },
};
