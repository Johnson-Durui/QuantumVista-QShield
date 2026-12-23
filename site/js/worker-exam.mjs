// The exam: official test cases run against qshield.wasm in this browser.
import { QShield } from './qshield.mjs';
import { runCase } from './cases.mjs';
import { serve } from './rpc.mjs';

let q, cases, results = [];
async function load() {
  q ??= await QShield.load(new URL('../wasm/qshield.wasm', import.meta.url));
  if (cases) return;
  const res = await fetch(new URL('../data/cases.json', import.meta.url));
  if (!res.ok) throw new Error(`cases.json: HTTP ${res.status}`);
  cases = (await res.json()).cases;
  // One case broken on purpose: the first byte of an official answer changed.
  const bad = structuredClone(cases.find((c) => c.op === 'mlkem.encaps' && c.expect === 'valid'));
  const k = bad.out.k;
  bad.out.k = (k.slice(0, 2) === '00' ? 'FF' : '00') + k.slice(2);
  bad.id = `corrupted/${bad.id}`; bad.corrupted = true;
  cases.push(bad);
}

serve({
  async list() {
    await load();
    return cases.map((c) => ({ suite: c.suite, src: c.src, expect: c.expect, corrupted: !!c.corrupted }));
  },
  async run(_, tell) {
    await load();
    results = [];
    const t0 = performance.now();
    let batch = [], last = t0;
    for (let i = 0; i < cases.length; i++) {
      const r = runCase(q, cases[i]);
      results[i] = r;
      batch.push(i, r.status === 'pass' ? 1 : r.status === 'fail' ? 2 : 3);
      const now = performance.now();
      if (now - last > 30) { tell({ batch, ms: now - t0 }); batch = []; last = now; }
    }
    const ms = performance.now() - t0;
    tell({ batch, ms });
    return { ms };
  },
  async detail({ i }) { await load(); return { c: cases[i], r: results[i] ?? null }; },
});
