// The spear: elliptic curves and the exact simulation of Shor's algorithm (spear.wasm).
// `plate` receives the public key only. A secret drawn here by `hide` stays here until `reveal`.
import { loadWasm } from './wasm.mjs';
import { Spear } from './spear.mjs';
import { serve } from './rpc.mjs';

const ready = loadWasm(new URL('../wasm/spear.wasm', import.meta.url)).then((ex) => new Spear(ex));
const curves = new Map();
let hidden = null;

async function curve(p) {
  const s = await ready;
  if (!curves.has(p)) curves.set(p, s.curve(p, 0, 7));
  return curves.get(p);
}

serve({
  async curve({ p }) {
    const c = await curve(p);
    return { p, G: c.G, r: c.r, N: c.N, points: c.points };
  },
  async publicKey({ p, d }) {
    const c = await curve(p);
    return (await ready).mul(c, c.G, d);
  },
  async walk({ p, d }) { // G, 2G, 3G ... dG
    const s = await ready, c = await curve(p);
    return Array.from({ length: d }, (_, i) => s.mul(c, c.G, i + 1));
  },
  async hide({ p }) {
    const s = await ready, c = await curve(p);
    hidden = 1 + (crypto.getRandomValues(new Uint32Array(1))[0] % (c.r - 1));
    return s.mul(c, c.G, hidden);
  },
  async reveal() { return hidden; },
  async plate({ p, Q, m, noise = 0, seed = 1 }) {
    const s = await ready, c = await curve(p);
    const t0 = performance.now();
    const res = s.distribution(c, Q, m, noise, seed);
    const ms = performance.now() - t0;
    const { single, assisted } = s.success(c, Q, m, res.r, res.prob);
    return { prob: res.prob, M: res.M, r: res.r, qubits: res.qubits, single, assisted, ms, transfer: [res.prob.buffer] };
  },
  async recover({ p, Q, m, j1, j2 }) { const s = await ready, c = await curve(p); return s.recover(c, Q, m, c.r, j1, j2, 0); },
  async errors({ max, seed, n }) { const s = await ready; return Array.from({ length: max + 1 }, (_, k) => (k ? s.errors(k, seed, n) : new Array(n).fill(0))); },
});
