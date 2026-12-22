// Runs official test vectors against the WebAssembly build in Node, and checks the
// Shor simulator against an independent reference computed here in JavaScript.
//   node scripts/check_wasm.mjs            (after python scripts/build_wasm.py)
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { QShield } from '../site/js/qshield.mjs';
import { loadWasm } from '../site/js/wasm.mjs';
import { runCase } from '../site/js/cases.mjs';
import { Spear } from '../site/js/spear.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const q = await QShield.load(readFileSync(join(root, 'site/wasm/qshield.wasm')));
let failed = 0;

function runAll(name, cases) {
  const t0 = performance.now();
  const tally = { pass: 0, fail: 0, skip: 0 };
  for (const c of cases) {
    const r = runCase(q, c);
    tally[r.status]++;
    if (r.status === 'fail') { failed++; if (failed <= 10) console.error('FAIL', c.id, r.detail); }
  }
  console.log(`${name}: ${cases.length} cases, ${tally.pass} passed, ${tally.fail} failed, ${tally.skip} skipped, ${((performance.now() - t0) / 1000).toFixed(1)} s`);
}

const page = JSON.parse(readFileSync(join(root, 'site/data/cases.json'), 'utf8'));
runAll('page selection (site/data/cases.json)', page.cases);
const core = gunzipSync(readFileSync(join(root, 'qshield/qshield/conformance/data/core.jsonl.gz'))).toString('utf8')
  .split('\n').filter((l) => l.trim()).map((l) => JSON.parse(l)).filter((c) => !c._meta);
runAll('committed core pack', core.filter((c) => c.op !== 'slhdsa.sign' || process.argv.includes('--slow')));

// Shor: compare spear.wasm with an independent computation that knows the secret d.
const spear = new Spear(await loadWasm(readFileSync(join(root, 'site/wasm/spear.wasm'))));
function reference(r, d, m) {
  const M = 1 << m, out = new Float64Array(M * M);
  const re = new Float64Array(M * M), im = new Float64Array(M * M);
  for (let v = 0; v < r; v++) {  // direct 2D DFT of each indicator, O(M^4/...) kept small: m <= 5
    for (let j1 = 0; j1 < M; j1++) for (let j2 = 0; j2 < M; j2++) {
      let sr = 0, si = 0;
      for (let x1 = 0; x1 < M; x1++) for (let x2 = 0; x2 < M; x2++) {
        if (((x2 - d * x1) % r + r) % r !== v) continue;
        const ph = -2 * Math.PI * (j1 * x1 + j2 * x2) / M;
        sr += Math.cos(ph); si += Math.sin(ph);
      }
      re[j1 * M + j2] = sr / (M * M); im[j1 * M + j2] = si / (M * M);
    }
    for (let i = 0; i < M * M; i++) out[i] += re[i] * re[i] + im[i] * im[i];
  }
  return out;
}
for (const [p, d, m] of [[13, 3, 4], [43, 7, 5]]) {
  const curve = spear.curve(p, 0, 7);
  const Q = spear.mul(curve, curve.G, d);
  const res = spear.distribution(curve, Q, m);
  const ref = reference(res.r, d, m);
  let maxDiff = 0;
  for (let i = 0; i < ref.length; i++) maxDiff = Math.max(maxDiff, Math.abs(ref[i] - res.prob[i]));
  console.log(`Shor p=${p} r=${res.r} m=${m}: max difference to the reference ${maxDiff.toExponential(2)}`);
  if (!(maxDiff < 1e-12)) { failed++; console.error('FAIL Shor distribution differs'); }
}
process.exit(failed ? 1 : 0);
