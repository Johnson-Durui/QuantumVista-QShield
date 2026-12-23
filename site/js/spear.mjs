// JavaScript face of spear.wasm: elliptic curves y^2 = x^3 + ax + b over small primes
// and the exact output distribution of Shor's algorithm for discrete logarithms.
import { Heap } from './wasm.mjs';

export class Spear {
  constructor(ex) { this.ex = ex; }

  #h(fn) { const h = new Heap(this.ex); try { return fn(h); } finally { h.free(); } }

  /** Curve with its points; G is the first point of largest order (the whole group when its order is prime). */
  curve(p, a, b) {
    return this.#h((h) => {
      const cap = 2 * p + 2;
      const buf = h.alloc(8 * cap);
      const n = this.ex.qv_ec_points(p, a, b, buf, cap);
      if (n < 0) throw new Error(`not a usable curve (code ${n})`);
      const view = new Int32Array(this.ex.memory.buffer, buf, 2 * n).slice();
      const points = [];
      for (let i = 0; i < n; i++) points.push([view[2 * i], view[2 * i + 1]]);
      let G = null, r = 0;
      for (const [x, y] of points) {
        const o = this.ex.qv_ec_order(p, a, b, x, y);
        if (o > r) { r = o; G = [x, y]; }
      }
      return { p, a, b, points, N: n + 1, G, r };
    });
  }

  mul(c, P, k) {
    return this.#h((h) => {
      const o = h.alloc(8);
      const rc = this.ex.qv_ec_mul(c.p, c.a, c.b, P[0], P[1], k, o, o + 4);
      if (rc < 0) throw new Error(`point multiplication failed (${rc})`);
      const x = h.i32(o), y = h.i32(o + 4);
      return x < 0 ? null : [x, y];
    });
  }

  /** Exact P(j1, j2) for the public key Q. noiseK > 0 nudges every point by a random small multiple of G (illustration). */
  distribution(c, Q, m, noiseK = 0, seed = 1) {
    return this.#h((h) => {
      const M = 1 << m;
      const prob = h.alloc(8 * M * M), info = h.alloc(16);
      const [qx, qy] = Q ?? [-1, -1];
      const rc = this.ex.qv_shor_distribution(c.p, c.a, c.b, c.G[0], c.G[1], qx, qy, m, noiseK, seed >>> 0, prob, info);
      if (rc < 0) throw new Error(`simulation failed (${rc})`);
      return { prob: new Float64Array(this.ex.memory.buffer, prob, M * M).slice(), N: h.i32(info), r: h.i32(info + 4),
        qubits: h.i32(info + 8), M };
    });
  }

  /** The first n errors that a noise setting adds inside the simulation. */
  errors(noiseK, seed, n) {
    return this.#h((h) => {
      const o = h.alloc(4 * n);
      const rc = this.ex.qv_shor_errors(noiseK, seed >>> 0, n, o);
      if (rc < 0) throw new Error(`errors failed (${rc})`);
      return Array.from(new Int32Array(this.ex.memory.buffer, o, n));
    });
  }

  /** Probability that one measurement yields the key: one rounding, or up to nine candidates checked against Q. */
  success(c, Q, m, r, prob) {
    return this.#h((h) => {
      const M = 1 << m;
      const p = h.alloc(8 * M * M), out = h.alloc(16);
      new Float64Array(this.ex.memory.buffer, p, M * M).set(prob);
      const [qx, qy] = Q ?? [-1, -1];
      const rc = this.ex.qv_shor_success(c.p, c.a, c.b, c.G[0], c.G[1], qx, qy, m, r, p, out, out + 8);
      if (rc < 0) throw new Error(`success computation failed (${rc})`);
      const dv = new DataView(this.ex.memory.buffer);
      return { single: dv.getFloat64(out, true), assisted: dv.getFloat64(out + 8, true) };
    });
  }

  /** Post-process one measured (j1, j2): returns the key or null. */
  recover(c, Q, m, r, j1, j2, mode = 0) {
    return this.#h((h) => {
      const o = h.alloc(4);
      const [qx, qy] = Q ?? [-1, -1];
      const rc = this.ex.qv_shor_recover(c.p, c.a, c.b, c.G[0], c.G[1], qx, qy, m, r, j1, j2, mode, o);
      return rc === 1 ? h.i32(o) : null;
    });
  }
}
