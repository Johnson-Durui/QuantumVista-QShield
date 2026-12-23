// Checks for the web page that need no browser: the strings, the arithmetic behind the plate
// against the simulator itself, the learning-with-errors demo, and the size budget.
//   node scripts/test_site.mjs          (after python scripts/build_wasm.py)
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { gzipSync } from 'node:zlib';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { strings } from '../site/js/strings.mjs';
import { SIZES } from '../site/js/exam.mjs';
import { ClosedForm, findSpots, readingToSteps, rulerReading, sumLine, toPlate, cellToReading } from '../site/js/pattern.mjs';
import { lwe } from '../site/js/lwe-core.mjs';
import { loadWasm } from '../site/js/wasm.mjs';
import { Spear } from '../site/js/spear.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
let failed = 0, passed = 0;
const check = (ok, what) => { if (ok) passed++; else { failed++; console.error('FAIL', what); } };

// strings: both languages complete, and index.html shows the Chinese text of every static key
const zh = Object.keys(strings.zh), en = Object.keys(strings.en);
check(zh.length === en.length && zh.every((k) => k in strings.en), `the two languages have the same keys (${zh.filter((k) => !(k in strings.en))} | ${en.filter((k) => !(k in strings.zh))})`);
const html = readFileSync(join(root, 'site/index.html'), 'utf8');
const used = [...html.matchAll(/<(\w+)[^>]*\sdata-t="([a-z0-9_]+)"[^>]*>(.*?)<\/\1>/g)];
check(used.length === html.split('data-t="').length - 1, 'every data-t element of index.html is read by this test');
for (const [, , key, text] of used) {
  check(key in strings.zh, `index.html uses a key that does not exist: ${key}`);
  if (typeof strings.zh[key] === 'string' && text) check(strings.zh[key] === text, `index.html text of ${key} differs from strings.mjs`);
}

// the terminal pictures on the page are the ones in the README, which the Python tests compare with the programs
{
  const plain = (t) => t.replace(/<\/?span[^>]*>/g, '').replaceAll('&gt;', '>').replaceAll('&lt;', '<').replaceAll('&amp;', '&').trim();
  const shown = [...html.matchAll(/<figure class="shot"><pre[^>]*>(.*?)<\/pre>/gs)].map((m) => plain(m[1]));
  for (const name of ['README.md', 'README.en.md']) {
    const readme = [...readFileSync(join(root, name), 'utf8').matchAll(/```console\r?\n(.*?)```/gs)].map((m) => plain(m[1]));
    check(shown.length === 2 && JSON.stringify(shown) === JSON.stringify(readme), `the terminal pictures of index.html and ${name} are the same`);
  }
}

// the exam's field is laid out before the cases arrive, from the numbers in exam.mjs
{
  const count = {};
  for (const c of JSON.parse(readFileSync(join(root, 'site/data/cases.json'), 'utf8')).cases) count[c.suite] = (count[c.suite] ?? 0) + 1;
  check(JSON.stringify(Object.entries(count).sort()) === JSON.stringify(Object.entries(SIZES).sort()), `SIZES in exam.mjs equals data/cases.json (${JSON.stringify(count)})`);
}

// the ruler's arithmetic
check(JSON.stringify(rulerReading(3, 5, 31)) === JSON.stringify({ d: 12, product: 36, turns: 1 }), 'ruler reads 3 right, 5 up as d = 12');
check(sumLine(3, 5, 31, rulerReading(3, 5, 31)) === '3 × 12 = 36 = 31 + 5', 'the sum line');
check(sumLine(-2, 7, 31, rulerReading(-2, 7, 31)) === '−2 × 12 = −24 = −31 + 7', 'the sum line with a negative step');
check(rulerReading(0, 5, 31) === null, 'a point straight above the centre gives no key');

// the plate: the closed form used while the dial turns equals the simulator at whole numbers,
// and every bright spot the page finds lies on y = d x (mod r)
const spear = new Spear(await loadWasm(readFileSync(join(root, 'site/wasm/spear.wasm'))));
const c = spear.curve(43, 0, 7), m = 7, M = 1 << m;
check(c.r === 31 && c.N === 31, 'y^2 = x^3 + 7 over 43 has 31 points, a prime number');
const form = new ClosedForm(c.r, M);
// the nudge at which the last bright spot is gone, as the page finds it (duo.mjs) and prints it under the shield
{
  const visible = (d, k) => findSpots(toPlate(spear.distribution(c, spear.mul(c, c.G, d), m, k, 7).prob, M), M, c.r).filter((s) => s.x || s.y).length;
  const start = readFileSync(join(root, 'site/js/duo.mjs'), 'utf8').match(/START = \{ d: (\d+), noise: (\d+), limit: (\d+) \}/).slice(1).map(Number);
  check(visible(start[0], start[2] - 1) > 0 && visible(start[0], start[2]) === 0, `for the first secret ${start[0]} the line disappears at ±${start[2]}`);
  let ok = start[1] === 13;
  for (let d = 1; d < c.r; d++) ok &&= visible(d, 11) > 0 && visible(d, 13) === 0 && visible(d, 14) === 0 && visible(d, 15) === 0;
  check(ok, 'for every secret the line disappears at ±12 or ±13 and stays away, so the first nudge of ±13 hides it');
}
// the numbers the READMEs quote: cases on the page, readings, qubits
{
  const cases = JSON.parse(readFileSync(join(root, 'site/data/cases.json'), 'utf8')).cases.length;
  const numbers = [cases.toLocaleString('en-US'), (M * M).toLocaleString('en-US'), String(2 * m + Math.ceil(Math.log2(c.r))), String(c.r)];
  for (const name of ['README.md', 'README.en.md']) {
    const text = readFileSync(join(root, name), 'utf8');
    for (const k of numbers) check(new RegExp(`(^|[^0-9,.])${k}([^0-9]|$)`, 'm').test(text), `${name} mentions ${k}`);
  }
}
for (const d of [1, 5, 12, 30]) {
  const Q = spear.mul(c, c.G, d), res = spear.distribution(c, Q, m);
  const plate = toPlate(res.prob, M), closed = form.plate(d);
  let worst = 0;
  for (let i = 0; i < plate.length; i++) worst = Math.max(worst, Math.abs(plate[i] - closed[i]));
  check(worst < 1e-6, `closed form equals the simulator for d = ${d} (worst ${worst.toExponential(1)})`);
  const spots = findSpots(plate, M, c.r).filter((s) => s.x || s.y);
  check(spots.length === c.r - 1, `d = ${d}: ${spots.length} bright spots found, ${c.r - 1} expected`);
  check(spots.every((s) => ((s.y - d * s.x) % c.r + c.r) % c.r === 0), `d = ${d}: every spot lies on y = d x (mod r)`);
  for (const s of spots.slice(0, 6)) { const a = rulerReading(s.x, s.y, c.r); if (a) check(a.d === d, `d = ${d}: the ruler on (${s.x}, ${s.y}) reads ${a.d}`); }
  // the page's own count of right readings equals the engine's single-reading success
  let right = 0;
  for (let cell = 0; cell < M * M; cell++) {
    const [j1, j2] = cellToReading((cell / M) | 0, cell % M, M), q = readingToSteps(j1, j2, M, c.r), a = rulerReading(q.x, q.y, c.r);
    if (a && a.d === d) right += plate[cell];
  }
  const { single } = spear.success(c, Q, m, c.r, res.prob);
  check(Math.abs(right - single) < 1e-6, `d = ${d}: the page's reading and the engine agree on the success rate (${right.toFixed(4)} / ${single.toFixed(4)})`);
}
// the noise is an illustration: at the page's default (13 of 15) nothing is left to read
{
  const Q = spear.mul(c, c.G, 12), res = spear.distribution(c, Q, m, 13, 7);
  const spots = findSpots(toPlate(res.prob, M), M, c.r).filter((s) => s.x || s.y);
  const { single } = spear.success(c, Q, m, c.r, res.prob);
  check(spots.length === 0, `noise 13: no bright spot left (${spots.length})`);
  check(single < 1.2 / (c.r - 1), `noise 13: reading is no better than guessing (${single.toFixed(4)})`);
  const e = spear.errors(13, 7, 50);
  check(e.every((v) => v >= -13 && v <= 13) && new Set(e).size > 10, 'errors stay within the setting and vary');
}

// learning with errors
{
  const clean = lwe.eliminate(96, false, 5), noisy = lwe.eliminate(96, true, 5);
  check(clean.ok === 96, `elimination without errors finds all 96 secret numbers (${clean.ok})`);
  check(noisy.ok < 20, `elimination with errors finds almost none (${noisy.ok} of 96)`);
  for (const n of [1, 3, 6]) { const r = lwe.brute(n, 40 + n); check(r.right && r.found === 1 && r.tries === 5 ** n, `trying all ${5 ** n} secrets for ${n} unknowns finds exactly the secret`); }
}

// index.html asks for every script that main.mjs imports, directly or not, at once
{
  const needed = new Set(), visit = (file) => { for (const [, f] of readFileSync(join(root, 'site/js', file), 'utf8').matchAll(/^import .*? from '\.\/([\w-]+\.mjs)'/gm)) if (!needed.has(f)) { needed.add(f); visit(f); } };
  visit('main.mjs');
  const listed = [...html.matchAll(/<link rel="modulepreload" href="js\/([\w-]+\.mjs)">/g)].map((m) => m[1]);
  check(needed.size > 5 && listed.length === needed.size && listed.every((f) => needed.has(f)), `index.html preloads exactly the scripts of the page: ${[...needed].sort().join(' ')}`);
}

// size budget: everything the page loads, compressed as a web server sends it
let total = 0;
const walk = (dir) => { for (const f of readdirSync(dir)) { const p = join(dir, f); if (statSync(p).isDirectory()) walk(p); else total += gzipSync(readFileSync(p)).length; } };
walk(join(root, 'site'));
check(total < 1.5e6, `the page with all its files is ${(total / 1e6).toFixed(2)} MB compressed (limit 1.5 MB)`);

console.log(`${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
