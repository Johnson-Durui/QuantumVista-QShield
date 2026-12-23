// The arithmetic behind the plate. No drawing here, so Node can test it (scripts/test_site.mjs).
//
// Shor's algorithm ends with two numbers read from the quantum computer, j1 and j2, each
// between 0 and M - 1. On the plate a reading sits j2 columns right of the middle and -j1 rows
// above it, both counted modulo M. The bright spots then lie at whole steps (x, y) of M / r
// cells with y = d * x (mod r), where d is the secret key and r the number of points on the curve.

export const mod = (a, n) => ((a % n) + n) % n;

/** The representative of a modulo r that lies nearest to zero. */
export const centred = (a, r) => { const v = mod(a, r); return v > r / 2 ? v - r : v; };

export const gcd = (a, b) => { a = Math.abs(a); b = Math.abs(b); while (b) [a, b] = [b, a % b]; return a; };

/** The simulator's P(j1, j2) laid out as the plate shows it: row 0 on top, reading (0, 0) in cell (M/2, M/2). */
export function toPlate(prob, M) {
  const out = new Float32Array(M * M), h = M >> 1;
  for (let row = 0; row < M; row++) {
    const j1 = mod(row - h, M);
    for (let col = 0; col < M; col++) out[row * M + col] = prob[j1 * M + mod(col - h, M)];
  }
  return out;
}

/** The reading (j1, j2) behind a cell of the plate. */
export const cellToReading = (row, col, M) => [mod(row - (M >> 1), M), mod(col - (M >> 1), M)];

// Closed form of the same distribution. It needs the secret, so the page uses it only for the
// frames between two whole numbers while the dial is turning; at rest the simulator's own
// output is shown. scripts/test_site.mjs checks that both agree at whole numbers.
//   P(x, y) = (1/r) * sum over k of f(x/M - k/r) * f(y/M - d*k/r),  f(t) = (sin(pi M t) / (M sin(pi t)))^2
const f = (t, M) => {
  const a = Math.sin(Math.PI * t);
  if (Math.abs(a) < 1e-9) return 1;
  const b = Math.sin(Math.PI * M * t) / (M * a);
  return b * b;
};

export class ClosedForm {
  constructor(r, M) {
    this.r = r; this.M = M;
    this.A = new Float32Array(M * r); this.B = new Float32Array(M * r);
    const h = M >> 1, half = (r - 1) >> 1;
    for (let c = 0; c < M; c++) for (let i = 0; i < r; i++) this.A[c * r + i] = f((c - h) / M - (i - half) / r, M);
  }
  plate(d, out = new Float32Array(this.M * this.M)) {
    const { r, M, A, B } = this, h = M >> 1, half = (r - 1) >> 1;
    for (let row = 0; row < M; row++) for (let i = 0; i < r; i++) B[row * r + i] = f((h - row) / M - (d * (i - half)) / r, M) / r;
    for (let row = 0; row < M; row++) {
      const b0 = row * r;
      for (let c = 0; c < M; c++) {
        const a0 = c * r;
        let t = 0;
        for (let i = 0; i < r; i++) t += A[a0 + i] * B[b0 + i];
        out[row * M + c] = t;
      }
    }
    return out;
  }
}

/** Bright spots, found in the picture itself: 3 x 3 blocks that hold at least `floor` of a full spot (1/r). */
export function findSpots(plate, M, r, floor = 0.06) {
  const at = (row, col) => plate[mod(row, M) * M + mod(col, M)];
  const spots = [];
  for (let row = 0; row < M; row++) for (let col = 0; col < M; col++) {
    const v = at(row, col);
    if (v * 9 * r < floor) continue;
    let sum = 0, sx = 0, sy = 0, top = true;
    for (let dy = -2; dy <= 2 && top; dy++) for (let dx = -2; dx <= 2; dx++) {
      const w = at(row + dy, col + dx);
      if (w > v || (w === v && (dy < 0 || (dy === 0 && dx < 0)))) { top = false; break; }
      if (Math.abs(dy) < 2 && Math.abs(dx) < 2) { sum += w; sx += w * dx; sy += w * dy; }
    }
    if (!top || sum * r < floor) continue;
    const cx = col - (M >> 1) + sx / sum, cy = (M >> 1) - row - sy / sum;
    spots.push({ x: Math.round((cx * r) / M), y: Math.round((cy * r) / M), weight: sum * r });
  }
  return spots;
}

/** One measured pair (j1, j2) in whole steps from the middle, as the algorithm rounds it. */
export function readingToSteps(j1, j2, M, r) {
  return { x: centred(Math.round((j2 * r) / M), r), y: centred(-Math.round((j1 * r) / M), r) };
}

/** What the ruler says for a spot x steps right and y steps up: the d with x * d = y (mod r), and the sum that shows it. */
export function rulerReading(x, y, r) {
  if (gcd(x, r) !== 1) return null;
  let d = 0;
  while (mod(x * d - y, r) !== 0) d++;
  const product = x * d;
  return { d, product, turns: (product - y) / r };
}

/** "3 × 12 = 36 = 31 + 5" */
export function sumLine(x, y, r, { d, product, turns }) {
  const n = (v) => (v < 0 ? `−${-v}` : `${v}`);
  const head = `${n(x)} × ${d} = ${n(product)}`;
  if (turns === 0) return head;
  const laps = turns === 1 ? `${r}` : turns === -1 ? `−${r}` : `${n(turns)} × ${r}`;
  return `${head} = ${laps}${y === 0 ? '' : y < 0 ? ` − ${-y}` : ` + ${y}`}`;
}

/** Draws cells with the plate's probabilities. */
export class Sampler {
  constructor(plate) {
    this.cum = new Float64Array(plate.length);
    let t = 0;
    for (let i = 0; i < plate.length; i++) { t += plate[i]; this.cum[i] = t; }
    this.total = t;
  }
  draw(u) {
    const v = u * this.total;
    let lo = 0, hi = this.cum.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (this.cum[mid] < v) lo = mid + 1; else hi = mid; }
    return lo;
  }
}

/** Small seeded generator for everything that is only drawn (grain positions): same seed, same picture. */
export function mulberry(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
