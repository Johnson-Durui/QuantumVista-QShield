// The two plates at the top of the page. Left: Shor's algorithm on a small curve, the ruler, the
// dial for the secret. Right, an illustration: the same small curve with a random error in every step.
import { connect } from './rpc.mjs';
import { ClosedForm, cellToReading, findSpots, readingToSteps, rulerReading, sumLine, toPlate } from './pattern.mjs';
import { FULL, Plate } from './plate.mjs';
import { Dial, Nudge, Ruler } from './instrument.mjs';

const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const rgb = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim().split(/\s+/).map(Number);
const $ = (s, root = document) => root.querySelector(s);

export const CURVE = { p: 43, m: 7 };   // y^2 = x^3 + 7 mod 43: 31 points with the one at infinity, a prime
export const START = { d: 12, noise: 13, limit: 12 }; // limit: the nudge at which the last bright spot is gone (tested)
const SEED = 7;                          // of the errors inside the simulation

/** One plate with its picture, its runs and its ruler. */
class Stage {
  constructor(root, onPlace) {
    this.root = root; this.n = FULL; this.seed = 1;
    this.plate = new Plate($('canvas', root));
    this.ruler = new Ruler($('.overlay', root), { onPlace });
  }
  colours() { this.plate.colours(rgb('--film-rgb'), rgb('--ink-rgb')); }
  fit() {
    const w = this.root.clientWidth;
    this.ruler.fit(w);
    if (this.plate.resize(w) && this.P) this.draw();
  }
  draw() { this.plate.setPattern(this.P, this.M, this.seed); this.plate.runs(this.n); }
  stop() { cancelAnimationFrame(this.raf); this.done?.(); this.done = null; }
  /** Fade from the present picture to P, then let the runs settle on it. */
  show(P, M, { fade = 180, seed = this.seed, n = this.n } = {}) {
    this.stop();
    const from = this.P?.length === P.length ? this.P : null;
    this.P = P; this.M = M; this.seed = seed; this.n = n;
    if (!from || !fade || still() || n < 1000) { this.draw(); return Promise.resolve(); }
    const mix = this.mix?.length === P.length ? this.mix : (this.mix = new Float32Array(P.length)), t0 = performance.now();
    return new Promise((resolve) => {
      this.done = resolve;
      const tick = (t) => {
        const k = Math.min(1, Math.max(0, (t - t0) / fade));
        if (k >= 1) { this.draw(); this.done = null; resolve(); return; }
        for (let i = 0; i < mix.length; i++) mix[i] = from[i] * (1 - k) + P[i] * k;
        this.plate.tone(mix, M, n);
        this.raf = requestAnimationFrame(tick);
      };
      this.raf = requestAnimationFrame(tick);
    });
  }
  /** Runs falling on the plate one after the other, then in floods. */
  expose(n, ms) {
    this.stop();
    this.n = n; this.plate.setPattern(this.P, this.M, this.seed);
    if (still() || !ms) { this.plate.runs(n); return Promise.resolve(); }
    const t0 = performance.now(), top = Math.log(n);
    return new Promise((resolve) => {
      this.done = resolve;
      const tick = (t) => {
        const k = Math.min(1, Math.max(0, (t - t0) / ms));
        this.plate.runs(Math.max(1, Math.round(Math.exp(top * k))));
        if (k < 1) this.raf = requestAnimationFrame(tick); else { this.done = null; resolve(); }
      };
      this.raf = requestAnimationFrame(tick);
    });
  }
}

export async function startPlates({ page, t }) {
  const spear = connect(new URL('./worker-spear.mjs', import.meta.url));
  const announce = () => page.emit('plates', { d: now.d, Q: now.Q, hidden: now.hidden, res: L.exact });
  const { p, m } = CURVE, M = 1 << m;
  const c = await spear('curve', { p });
  const { r } = c, half = (r - 1) >> 1, form = new ClosedForm(r, M);
  const hops = await spear('walk', { p, d: r - 1 }); // G, 2G, ... public knowledge, used to check a reading
  const errors = await spear('errors', { max: half, seed: SEED, n: 240 });
  const now = { d: START.d, noise: START.noise, Q: hops[START.d - 1], hidden: false, limit: { secret: START.d, limit: START.limit } };
  const isKey = (d) => d > 0 && hops[d - 1][0] === now.Q[0] && hops[d - 1][1] === now.Q[1];

  const L = new Stage($('#spear-plate'), () => placed(L));
  const R = new Stage($('#shield-plate'), () => placed(R));
  const placed = (s) => { write(); if (now.hidden) uncover(s); };
  page.listeners.add((what) => { if (what === 'lang') write(); });
  const stages = [L, R];
  for (const s of stages) { s.colours(); s.ruler.setGrid(r); s.fit(); }
  page.listeners.add((what) => { if (what === 'theme') for (const s of stages) { s.colours(); if (s.P) s.draw(); } write(); });
  new ResizeObserver(() => { for (const s of stages) s.fit(); }).observe(L.root);

  // ---- what the runs on a plate say
  function judge(s) {
    s.good = new Uint8Array(M * M); s.at = new Array(M * M);
    for (let cell = 0; cell < M * M; cell++) {
      const [j1, j2] = cellToReading((cell / M) | 0, cell % M, M), q = readingToSteps(j1, j2, M, r);
      const a = rulerReading(q.x, q.y, r);
      s.at[cell] = q; s.good[cell] = a && isKey(a.d) ? 1 : 0;
    }
  }
  function tally(s) { let k = 0; for (let i = 0; i < s.n; i++) { const [row, col] = s.plate.cellOfRun(i); k += s.good[row * M + col]; } return k; }
  /** What the ruler may be laid on: bright spots of a full plate, or single readings when there are few runs. */
  function targets(s) {
    if (s.n >= 1000) return s.bright;
    const seen = new Map();
    for (let i = 0; i < s.n; i++) { const [row, col] = s.plate.cellOfRun(i), q = s.at[row * M + col]; if (q.x || q.y) seen.set(`${q.x},${q.y}`, q); }
    return [...seen.values()];
  }
  const near = (list) => {
    const size = (q) => Math.hypot(q.x, q.y) + (q.x > 0 && q.y > 0 ? 0 : 40);
    return list.filter((q) => q.x && rulerReading(q.x, q.y, r)).sort((a, b) => size(a) - size(b))[0];
  };
  function lay(s, animate) {
    const list = targets(s);
    s.ruler.setSpots(list);
    const q = near(list);
    if (q && !now.hidden) s.ruler.place(q.x, q.y, { animate }); else s.ruler.clear(); // a hidden key is left to the visitor
  }

  // ---- the lines under the plates
  const num = (n) => n.toLocaleString('en-US');
  function write() {
    for (const s of stages) {
      const box = s === L ? $('#spear-says') : $('#shield-says'), q = s.ruler.target, a = q && rulerReading(q.x, q.y, r), ok = a && isKey(a.d);
      const bright = s.bright?.filter((b) => b.x || b.y).length ?? 0;
      const line = (i, text, mark = '') => { const n = box.children[i]; n.lastElementChild.innerHTML = text; n.dataset.mark = mark; };
      const sum = () => sumLine(q.x, q.y, r, a).replace(`× ${a.d} `, `× <b>${a.d}</b> `);
      if (q && !a) { line(0, t('measure', q.x, q.y)); line(1, t('no_sum')); line(2, t('no_check')); }
      else if (q) { line(0, t('measure', q.x, q.y)); line(1, sum()); line(2, ok ? t('is_key', a.d) : t('not_key', a.d), ok ? 'yes' : 'no'); }
      else if (s === L || s.ruler.spots.length) { line(0, t('lay_ruler')); line(1, '…'); line(2, '…'); }
      else { line(0, t('spots_left', bright, r - 1)); line(1, t('no_ruler')); line(2, t('no_key'), 'no'); }
      const k = s.tally ?? 0;
      $('b', s === L ? $('#spear-count') : $('#shield-count')).textContent = num(k);
      $('span', s === L ? $('#spear-count') : $('#shield-count')).textContent = s === L ? t('count_spear', num(s.n)) : t('count_shield', num(s.n));
      if (s === R) $('small', $('#shield-count')).textContent = t('luck', num(Math.round(s.n / (r - 1))));
      const cv = $('canvas', s.root);
      cv.setAttribute('aria-label', s === L ? t('alt_spear', r - 1) : t('alt_shield', now.noise, bright, r - 1));
      s.ruler.knob.setAttribute('aria-label', t('knob'));
    }
    for (const b of document.querySelectorAll('[data-runs]')) b.setAttribute('aria-pressed', String(+b.dataset.runs === L.n));
    $('#hide').textContent = t('hide');
    $('#nudge-by').textContent = `±${now.noise}`;
  }

  // ---- exposures
  let turn = 0;
  async function develop(s, noise) {
    const res = await spear('plate', { p, Q: now.Q, m, noise, seed: SEED });
    return { P: toPlate(res.prob, res.M), res };
  }
  /** The nudge from which on no bright spot is left: 12 or 13, depending on the key. Tried from the top down. */
  async function findLimit(secret) {
    const Q = now.Q;
    let k = half;
    for (; k > 0; k--) {
      const { P } = await develop(R, k);
      if (now.Q !== Q) return;
      if (findSpots(P, M, r).some((s) => s.x || s.y)) break;
    }
    now.limit = { secret, limit: k + 1 };
    page.emit('limit');
  }
  async function take(s, noise, opt = {}) {
    const id = (s.job = (s.job ?? 0) + 1);
    s.root.dataset.busy = '1';
    const { P, res } = await develop(s, noise);
    if (id !== s.job) return;
    s.exact = res; s.bright = findSpots(P, M, r);
    await s.show(P, M, opt);
    if (id !== s.job) return;
    judge(s); s.tally = tally(s); lay(s, opt.animate ?? false); write();
    s.root.dataset.taken = id; s.root.dataset.busy = '0'; // for scripts/test_page.mjs
    if (s === L) announce();
  }
  const both = (opt) => Promise.all([take(L, 0, opt), take(R, now.noise, opt)]);

  function cover(on) { now.hidden = on; dial.hide(on); if (on) for (const s of stages) s.ruler.clear(); }
  async function uncover(solved) {
    const q = solved.ruler.target, a = q && rulerReading(q.x, q.y, r);
    if (!a || !isKey(a.d)) return;
    const id = turn;
    await new Promise((f) => setTimeout(f, still() ? 0 : 650));
    if (id !== turn || !now.hidden) return;
    now.d = await spear('reveal');
    dial.show(now.d); cover(false);
    for (const s of stages) if (s !== solved) lay(s, true);
    write(); announce();
  }

  const dial = new Dial($('#dial'), {
    min: 1, max: r - 1, value: now.d,
    onTurn: (d) => {
      if (now.hidden) cover(false);
      L.stop(); L.job = (L.job ?? 0) + 1;
      form.plate(d, form.out ??= new Float32Array(M * M));
      L.plate.tone(form.out, M); L.P = form.out.slice(); L.ruler.clear(true);
    },
    onSet: (d) => { turn++; now.d = d; now.Q = hops[d - 1]; both({ fade: 120, seed: 100 + d }).then(() => findLimit(d)); },
  });
  const nudge = new Nudge($('#nudge'), {
    max: half, value: now.noise, errors: (k, n) => errors[k].slice(0, n),
    onChange: (k) => { now.noise = k; $('#nudge-by').textContent = `±${k}`; take(R, k, { fade: 140 }); },
  });
  $('#hide').addEventListener('click', async () => {
    turn++; now.Q = await spear('hide', { p }); cover(true); write(); announce();
    await both({ fade: 200, seed: 1000 + turn });
    findLimit('hidden');
  });
  let shot = 0;
  for (const b of document.querySelectorAll('[data-runs]')) b.addEventListener('click', async () => {
    const n = +b.dataset.runs; shot++;
    await Promise.all(stages.map(async (s, i) => {
      s.ruler.clear(true); s.seed = 5000 + 2 * shot + i; s.n = n;
      await s.expose(n, n === 1 ? 0 : n === 100 ? 500 : 1500);
      s.tally = tally(s); lay(s, true);
    }));
    write();
  });

  // ---- the first look: both plates develop alike, then the errors come in on the right.
  // The page does not wait for it: the chapters below are drawn at once.
  const quiet = still() || new URLSearchParams(location.search).has('still') || document.hidden;
  const words = { L: $('#spear-says').closest('.half'), R: $('#shield-says').closest('.half') };
  write();
  const opening = (async () => {
    if (quiet) { await both({ fade: 0, seed: 12 }); document.documentElement.dataset.ready = '1'; return; }
    for (const w of Object.values(words)) w.classList.add('developing');
    const [a, ...noisy] = await Promise.all([develop(L, 0), ...Array.from({ length: now.noise }, (_, k) => develop(R, k + 1))]);
    L.exact = a.res; announce();
    let left = false;
    const leave = () => { left = true; for (const s of stages) s.stop(); };
    for (const s of stages) { s.root.addEventListener('pointerdown', leave, { once: true }); s.P = a.P; s.M = M; s.seed = s === L ? 12 : 13; }
    nudge.show(0); $('#nudge-by').textContent = '±0';
    document.documentElement.dataset.ready = '1';
    await Promise.all(stages.map((s) => s.expose(FULL, 2600)));
    words.L.classList.remove('developing');
    if (!left) { L.bright = findSpots(a.P, M, r); judge(L); L.tally = tally(L); lay(L, true); write(); $('#nudge-by').textContent = '±0'; }
    for (let k = 1; k <= now.noise && !left; k++) { nudge.show(k); $('#nudge-by').textContent = `±${k}`; await R.show(noisy[k - 1].P, M, { fade: 150, n: FULL }); }
    nudge.show(now.noise);
    await both({ fade: 0 });
    words.R.classList.remove('developing');
  })();
  return { spear, curve: c, hops, start: START.d, announce, limit: () => now.limit, opening };
}
