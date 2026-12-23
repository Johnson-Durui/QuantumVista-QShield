// Draws a plate: either the runs one by one, each a grain of ink, or the expected darkness after
// that many runs (used while something moves). Both use the same grain size and the same blur, so
// the smooth picture is what the grains converge to. Darkness follows photographic film:
// 1 - exp(-exposure), so a spot that is hit often saturates instead of growing without limit.
import { Sampler, mulberry } from './pattern.mjs';

const SIGMA = 0.5;          // how far a grain may land from the centre of its cell, in cells
export const FULL = 100000; // runs of a fully exposed plate

export class Plate {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d', { alpha: false });
    this.S = 0;
  }

  resize(cssSize, dpr = Math.min(globalThis.devicePixelRatio || 1, 2.5)) {
    const S = Math.max(64, Math.round(cssSize * dpr));
    if (S === this.S) return false;
    this.S = S; this.dpr = dpr;
    this.canvas.width = this.canvas.height = S;
    this.image = this.ctx.createImageData(S, S);
    this.pixels = new Uint32Array(this.image.data.buffer);
    this.T = new Float32Array(S * S);
    this.kernels = {};
    this.drawn = 0;
    return true;
  }

  colours(paper, ink) {
    this.lut = new Uint32Array(1024);
    for (let i = 0; i < 1024; i++) {
      const t = i / 1023;
      const c = [0, 1, 2].map((k) => Math.round(paper[k] * (1 - t) + ink[k] * t));
      this.lut[i] = (255 << 24) | (c[2] << 16) | (c[1] << 8) | c[0];
    }
  }

  setPattern(plate, M, seed = 1) {
    this.P = plate; this.M = M; this.seed = seed;
    this.grains = null; this.drawn = 0;
  }

  // ---- expected darkness after n runs
  #kernel(M) {
    if (this.kernels[M]) return this.kernels[M];
    const { S } = this, cell = S / M, reach = 2, taps = 2 * reach + 2;
    const at = new Int32Array(S * taps), w = new Float32Array(S * taps);
    for (let X = 0; X < S; X++) {
      const u = (X + 0.5) / cell; // cell c is centred on u = c, so the middle cell M/2 sits in the middle of the plate
      const c0 = Math.floor(u) - reach;
      for (let i = 0; i < taps; i++) {
        const c = c0 + i, q = (u - c) / SIGMA;
        at[X * taps + i] = ((c % M) + M) % M;
        w[X * taps + i] = Math.exp(-0.5 * q * q) / (SIGMA * Math.sqrt(2 * Math.PI) * cell);
      }
    }
    return (this.kernels[M] = { at, w, taps });
  }

  /** In canvas pixels. A share of the plate, so a phone shows the same picture; the first few runs are drawn large. */
  grainRadius(n) {
    const t = Math.min(1, Math.log10(Math.max(1, n)) / 4);
    return this.S * (0.00108 + 0.0062 * (1 - t) ** 1.5);
  }

  tone(plate = this.P, M = this.M, runs = FULL) {
    const { S, lut, pixels } = this, { at, w, taps } = this.#kernel(M);
    const R = this.grainRadius(runs);
    const strength = runs * Math.PI * R * R;
    const rows = (this.rows && this.rows.length === M * S) ? this.rows : (this.rows = new Float32Array(M * S));
    for (let r = 0; r < M; r++) {
      const src = r * M, dst = r * S;
      for (let X = 0; X < S; X++) {
        const k = X * taps;
        let t = 0;
        for (let i = 0; i < taps; i++) t += plate[src + at[k + i]] * w[k + i];
        rows[dst + X] = t * strength;
      }
    }
    if (!this.exp) { this.exp = new Uint16Array(4096); for (let i = 0; i < 4096; i++) this.exp[i] = Math.round(1023 * (1 - Math.exp(-i / 512))); }
    const { exp } = this, line = this.line?.length === S ? this.line : (this.line = new Float32Array(S));
    for (let Y = 0; Y < S; Y++) {
      line.fill(0);
      const k = Y * taps;
      for (let i = 0; i < taps; i++) {
        const wt = w[k + i], src = at[k + i] * S;
        if (wt < 1e-7) continue;
        for (let X = 0; X < S; X++) line[X] += rows[src + X] * wt;
      }
      const o = Y * S;
      for (let X = 0; X < S; X++) { const q = line[X] * 512; pixels[o + X] = lut[exp[q > 4095 ? 4095 : q | 0]]; }
    }
    this.ctx.putImageData(this.image, 0, 0);
    this.drawn = 0;
  }

  // ---- the runs themselves
  #sample() {
    if (this.grains) return this.grains;
    const { M, seed } = this, rnd = mulberry(seed), pick = new Sampler(this.P);
    const cell = new Uint32Array(FULL), x = new Float32Array(FULL), y = new Float32Array(FULL);
    for (let i = 0; i < FULL; i++) {
      const c = pick.draw(rnd());
      const a = 2 * Math.PI * rnd(), b = SIGMA * Math.sqrt(-2 * Math.log(1 - rnd()));
      cell[i] = c;
      x[i] = (((c % M) + b * Math.cos(a)) / M + 1) % 1;
      y[i] = (((c / M) | 0) + b * Math.sin(a)) / M;
      if (y[i] < 0) y[i] += 1;
    }
    return (this.grains = { cell, x, y });
  }
  cellOfRun(i) { const c = this.#sample().cell[i]; return [(c / this.M) | 0, c % this.M]; }

  runs(n) {
    const g = this.#sample(), { S, T, lut, pixels } = this;
    const R = this.grainRadius(n);
    let from = this.drawn;
    if (!from || n < from || Math.abs(R - this.radius) > 0.02) { T.fill(1); from = 0; this.radius = R; }
    const e = Math.ceil(R + 1), alpha = 0.97 - 0.4 * Math.min(1, Math.log10(Math.max(1, n)) / 5);
    for (let i = from; i < n; i++) {
      for (let wx = -1; wx < 2; wx++) { // a grain on the edge shows on both sides: the plate repeats
        const cx = (g.x[i] + wx) * S;
        if (cx < -e || cx > S + e) continue;
        for (let wy = -1; wy < 2; wy++) {
          const cy = (g.y[i] + wy) * S;
          if (cy < -e || cy > S + e) continue;
          const x0 = Math.max(0, Math.floor(cx - R - 0.5)), x1 = Math.min(S - 1, Math.ceil(cx + R - 0.5));
          const y0 = Math.max(0, Math.floor(cy - R - 0.5)), y1 = Math.min(S - 1, Math.ceil(cy + R - 0.5));
          for (let py = y0; py <= y1; py++) for (let px = x0; px <= x1; px++) {
            const q = R + 0.5 - Math.hypot(px + 0.5 - cx, py + 0.5 - cy);
            if (q > 0) T[py * S + px] *= 1 - alpha * Math.min(1, q);
          }
        }
      }
    }
    for (let i = 0; i < T.length; i++) pixels[i] = lut[((1 - T[i]) * 1023) | 0];
    this.ctx.putImageData(this.image, 0, 0);
    this.drawn = n;
  }
}
