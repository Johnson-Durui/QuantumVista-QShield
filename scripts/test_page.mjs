// The page in a real browser: what visitors read after they press, turn and slide things.
//   npm ci --prefix scripts && node scripts/test_page.mjs        (needs Google Chrome)
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { dirname, extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { strings } from '../site/js/strings.mjs';

const { chromium } = createRequire(import.meta.url)('playwright-core');
const site = join(dirname(fileURLToPath(import.meta.url)), '..', 'site');
let passed = 0, failed = 0;
const check = (ok, what) => { if (ok) passed++; else { failed++; console.error('FAIL', what); } };

const TYPES = { '.html': 'text/html', '.css': 'text/css', '.mjs': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.svg': 'image/svg+xml', '.jpg': 'image/jpeg' };
const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname)).replace(/^[\\/]+/, '') || 'index.html';
  try {
    const body = await readFile(join(site, path));
    res.writeHead(200, { 'content-type': TYPES[extname(path)] ?? 'application/octet-stream' }).end(body);
  } catch { res.writeHead(404).end(); }
});
await new Promise((ready) => server.listen(0, '127.0.0.1', ready));
const base = `http://127.0.0.1:${server.address().port}/`;
const browser = await chromium.launch({ channel: 'chrome' });

/** Opens the page as one kind of visitor, runs `what`, and checks that nothing went wrong on the way. */
async function visit(name, { locale, width = 1440, height = 900, phone = false }, what) {
  const context = await browser.newContext({ locale, viewport: { width, height }, isMobile: phone, hasTouch: phone, reducedMotion: 'reduce' });
  const page = await context.newPage(), wrong = [];
  page.setDefaultTimeout(120_000);
  page.on('pageerror', (e) => wrong.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') wrong.push(m.text()); });
  page.on('request', (r) => { if (!r.url().startsWith(base) && !r.url().startsWith('blob:') && !r.url().startsWith('data:')) wrong.push(`asked another server: ${r.url()}`); });
  await page.goto(base);
  await page.waitForFunction(() => document.documentElement.dataset.ready === '1');
  try { await what(page, strings[locale.startsWith('zh') ? 'zh' : 'en']); } catch (e) { wrong.push(`${e.message.split('\n')[0]} (line ${e.stack.match(/test_page\.mjs:(\d+)/)?.[1]})`); }
  check(wrong.length === 0, `${name}: ${wrong.join(' | ')}`);
  await context.close();
}

const text = (page, selector) => page.locator(selector).innerText();
const says = async (page, plate) => (await page.locator(`#${plate}-says dd`).allInnerTexts()).map((s) => s.trim());
const mark = (page, plate) => page.locator(`#${plate}-says > div`).nth(2).getAttribute('data-mark');
/** Does something that takes new plates and waits until these plates are shown. */
async function redraw(page, plates, act) {
  const before = await Promise.all(plates.map((p) => page.locator(`#${p}-plate`).getAttribute('data-taken')));
  await act();
  for (const [i, p] of plates.entries()) await page.waitForFunction(([id, old]) => +document.getElementById(id).dataset.taken > +(old ?? 0) && document.getElementById(id).dataset.busy === '0', [`${p}-plate`, before[i]]);
}
const key = (page, selector, k) => page.locator(selector).press(k);

for (const locale of ['zh-CN', 'en-US']) {
  await visit(`${locale}, plates`, { locale }, async (page, t) => {
    check((await text(page, '.half.shield')).replaceAll('\u2060', '').includes(t.illustration), `${locale}: the shield plate says that it is an illustration`);

    // both halves stay level, and the caption is on the first screen
    const tops = await page.evaluate(() => ['.plate', '.cap', '.control', '.row', '.says', '.count'].map((s) => [...document.querySelectorAll(`.half ${s}`)].map((e) => Math.round(e.getBoundingClientRect().top))));
    check(tops.every(([a, b]) => Math.abs(a - b) <= 1) && tops[1][1] < 850, `${locale}: the two halves are level (${JSON.stringify(tops)})`);

    // the note names the nudge at which the line disappears, and it is true at every position of the slider
    const limit = async () => +(await text(page, '#plate-note')).match(/±(\d+)/)[1];
    for (const secret of [12, 13]) {
      if (secret !== 12) await redraw(page, ['spear', 'shield'], () => key(page, '#dial', 'ArrowRight'));
      await page.waitForFunction((d) => document.getElementById('plate-note').dataset.secret === String(d), secret);
      const gone = await limit();
      await redraw(page, ['shield'], () => key(page, '#nudge', 'Home'));
      for (let k = 0; k <= 15; k++) {
        if (k) await redraw(page, ['shield'], () => key(page, '#nudge', 'ArrowRight'));
        const reads = (await mark(page, 'shield')) === 'yes';
        check(reads === (k < gone), `${locale}, secret ${secret}, nudge ±${k}: the ruler ${reads ? 'reads the key' : 'reads nothing'}, the note says the line disappears at ±${gone}`);
        check((await limit()) === gone, `${locale}, nudge ±${k}: the note does not follow the slider`);
      }
    }

    // a hidden key stays hidden until the visitor lays a ruler, on either plate
    for (const [nudge, plate] of [[0, 'spear'], [3, 'shield'], [15, 'spear']]) {
      await key(page, '#nudge', 'Home');
      for (let k = 0; k < nudge; k++) await key(page, '#nudge', 'ArrowRight');
      await redraw(page, ['spear', 'shield'], () => page.click('#hide'));
      for (const p of ['spear', 'shield']) {
        const nothing = p === 'shield' && nudge === 15, lines = await says(page, p);
        check(nothing ? lines[2] === t.no_key : lines.join() === `${t.lay_ruler},…,…`, `${locale}, hidden key, nudge ±${nudge}: the ${p} plate says ${lines.join(' / ')}`);
      }
      const film = page.locator(`#${plate}-plate .overlay`), box = await film.boundingBox();
      await film.click({ position: { x: box.width * 0.62, y: box.height * 0.31 } }); // anywhere: the ruler takes the nearest bright spot
      await page.waitForFunction(() => !document.getElementById('dial').classList.contains('covered'));
      check((await mark(page, plate)) === 'yes', `${locale}, nudge ±${nudge}: a ruler on the ${plate} plate finds the hidden key`);
    }
    await page.click('#lang'); await page.click('#theme'); await page.click('#lang');
  });

  await visit(`${locale}, chapters`, { locale }, async (page, t) => {
    await page.locator('#more').scrollIntoViewIfNeeded();
    for (const n of [12, 13]) { // the same button twice in a row
      await page.waitForFunction((label) => { const b = document.getElementById('more'); return !b.disabled && b.textContent === label; }, t.more(n));
      await page.click('#more');
    }
    await page.waitForFunction((label) => document.getElementById('more').textContent === label && !document.getElementById('more').disabled, t.more(14));
    await page.locator('#exam button').first().scrollIntoViewIfNeeded();
    await page.locator('#exam').getByRole('button', { name: t.run }).click();
    await page.waitForFunction((words) => document.getElementById('exam').innerText.replaceAll(',', '').includes(words), locale === 'zh-CN' ? '通过 2051 · 不通过 1' : '2051 passed · 1 failed');
    await page.locator('#sign canvas').first().scrollIntoViewIfNeeded();
    await page.waitForFunction((word) => document.getElementById('sign').innerText.split(word).length === 4, t.valid);
    passed += 3;
  });

  await visit(`${locale}, phone`, { locale, width: 360, height: 740, phone: true }, async (page) => {
    for (const id of ['spear', 'shield', 'exam', 'sign', 'programs']) { await page.locator(`#${id}`).scrollIntoViewIfNeeded(); await page.waitForTimeout(100); }
    const small = await page.evaluate(() => {
      const found = new Set(), walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n = walk.nextNode(); n; n = walk.nextNode()) {
        const e = n.parentElement, size = parseFloat(getComputedStyle(e).fontSize);
        if (n.data.trim() && e.getClientRects().length && !e.closest('svg, .dots, script, style, sup, sub, .plate-lines') && size < 12) found.add(`${size} px: ${n.data.trim().slice(0, 40)}`);
      }
      return [...found];
    });
    check(small.length === 0, `${locale}, phone: text smaller than 12 px: ${small.slice(0, 4).join(' | ')}`);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth); // innerWidth would grow with the page
    check(wide <= 0, `${locale}, phone: the page is ${wide} px wider than the screen`);
    const cut = await page.evaluate(() => { const i = document.getElementById('sentence'); return i.value.length ? i.scrollWidth - i.clientWidth : 999; });
    check(cut <= 0, `${locale}, phone: the sentence to sign is cut off by ${cut} px`);
  });
}

await browser.close();
server.close();
console.log(`${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
