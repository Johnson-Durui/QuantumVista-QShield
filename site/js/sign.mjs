// The signature chapter: every byte a point; flip one and verification fails.
import { connect } from './rpc.mjs';

const $ = (s, root = document) => root.querySelector(s);
const rgb = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/** Lays out the three signatures at their real sizes and returns the function that signs. */
export function mountSign({ page, t }) {
  let worker = null;
  const work = (...a) => (worker ??= connect(new URL('./worker-sign.mjs', import.meta.url)))(...a);
  const input = $('#sentence'), figs = [...document.querySelectorAll('#sigs figure')];
  const panes = figs.map((fig) => ({ fig, alg: fig.dataset.alg, cv: $('canvas', fig), sig: null, flips: new Set(), ok: null, ms: 0, job: 0 }));
  let text = '';

  const size = (n) => Math.ceil(Math.sqrt(n));
  const pitch = () => Math.min(innerWidth < 600 ? 4 : 6, $('#sigs').clientWidth / size(7856)); // one scale for all three; the largest fits
  function draw(p) {
    const n = p.sig?.length ?? { schnorr: 64, mldsa: 3309, slh: 7856 }[p.alg], side = size(n), s = pitch(), dpr = Math.min(devicePixelRatio || 1, 2);
    p.cv.width = p.cv.height = Math.round(side * s * dpr); p.cv.style.width = p.cv.style.height = `${side * s}px`;
    const g = p.cv.getContext('2d'); g.scale(dpr, dpr);
    const ink = rgb('--ink-rgb'), red = `rgb(${rgb('--red-rgb')})`;
    for (let i = 0; i < n; i++) {
      const x = (i % side + 0.5) * s, y = ((i / side | 0) + 0.5) * s;
      const v = p.sig ? p.sig[i] : 0;
      g.beginPath(); g.fillStyle = p.sig ? `rgb(${ink} / ${(0.12 + 0.88 * v / 255).toFixed(3)})` : `rgb(${ink} / .08)`;
      g.arc(x, y, s * 0.36, 0, 7); g.fill();
      if (p.flips.has(i)) { g.beginPath(); g.strokeStyle = red; g.lineWidth = 1.5; g.arc(x, y, s * 0.9, 0, 7); g.stroke(); }
    }
    const v = $('.verdict', p.fig);
    const head = `<span class="size">${t('bytes', n)}</span>`;
    if (!p.sig) v.innerHTML = `${head}<span>${t('signing')}</span>`;
    else if (p.ok) v.innerHTML = `${head}<span class="yes">${t('valid')}</span><small>${t('signed_in', Math.max(1, Math.round(p.ms)))}</small>`;
    else v.innerHTML = `${head}<span class="no">${t('invalid', [...p.flips].at(-1))}</span>`;
  }
  async function verify(p) {
    const job = ++p.job;
    const ok = await work('verify', { alg: p.alg, text, sig: p.sig });
    if (job === p.job) { p.ok = ok; draw(p); }
  }
  async function signAll() {
    const mine = (text = input.value || t('sentence'));
    for (const p of panes) { p.sig = null; p.flips.clear(); draw(p); }
    for (const p of panes) { // fast ones first; SLH-DSA takes about half a second
      const { sig, ms } = await work('sign', { alg: p.alg, text: mine });
      if (mine !== text) return;
      p.sig = sig; p.ms = ms; await verify(p);
    }
  }
  for (const p of panes) {
    const flip = (i) => { if (!p.sig || i < 0 || i >= p.sig.length) return; p.sig[i] ^= 0x80; if (p.flips.has(i)) p.flips.delete(i); else p.flips.add(i); draw(p); verify(p); };
    p.cv.addEventListener('click', (e) => {
      const b = p.cv.getBoundingClientRect(), s = pitch(), side = size(p.sig?.length ?? 1);
      const col = Math.floor((e.clientX - b.left) / s), row = Math.floor((e.clientY - b.top) / s);
      if (col >= 0 && col < side) flip(row * side + col);
    });
    p.cv.tabIndex = 0;
    p.cv.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); flip(p.flips.size ? [...p.flips].at(-1) : Math.floor((p.sig?.length ?? 0) / 2)); } });
  }
  let timer = 0;
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(signAll, 350); });
  page.listeners.add((what) => {
    if (what === 'lang' && (!input.value || input.value === input.dataset.auto)) { input.value = input.dataset.auto = t('sentence'); signAll(); return; }
    for (const p of panes) draw(p);
  });
  addEventListener('resize', () => { for (const p of panes) draw(p); });
  input.value = input.dataset.auto = t('sentence');
  for (const p of panes) draw(p);
  return signAll;
}
