// The shield chapter: elimination with and without the nudge, then trying every secret.
import { connect } from './rpc.mjs';
import { Q } from './lwe-core.mjs';

const $ = (s, root = document) => root.querySelector(s);
const rgb = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const fmt = (x) => x.toLocaleString('en-US');

/** Lays out the chapter and returns the function that sets it to work. */
export function mountShield({ page, t, plateLimit }) {
  let worker = null;
  const work = (...a) => (worker ??= connect(new URL('./worker-lwe.mjs', import.meta.url)))(...a);
  const cards = [...document.querySelectorAll('#shield .card')];
  const N = 768, last = { solved: null };

  function drawCard(card, res) {
    const cv = $('canvas', card), cols = 48, rows = N / cols;
    const w = card.clientWidth, pitch = w / cols, dpr = Math.min(devicePixelRatio || 1, 2);
    cv.width = Math.round(w * dpr); cv.height = Math.round(rows * pitch * dpr); // as wide as the card, 3 : 1 in the stylesheet
    const g = cv.getContext('2d'); g.scale(dpr, dpr);
    const ink = `rgb(${rgb('--ink-rgb')})`, red = `rgb(${rgb('--red-rgb')})`, faint = `rgb(${rgb('--ink-rgb')} / .16)`;
    for (let i = 0; i < N; i++) {
      const x = (i % cols + 0.5) * pitch, y = ((i / cols | 0) + 0.5) * pitch, r = pitch * 0.3;
      g.beginPath();
      if (!res) { g.fillStyle = faint; g.arc(x, y, r * 0.7, 0, 7); g.fill(); continue; }
      if (res.right[i]) { g.fillStyle = ink; g.arc(x, y, r, 0, 7); g.fill(); }
      else { g.strokeStyle = red; g.lineWidth = 1.2; g.moveTo(x - r, y - r); g.lineTo(x + r, y + r); g.moveTo(x + r, y - r); g.lineTo(x - r, y + r); g.stroke(); }
    }
    $('.out', card).innerHTML = res ? t('solved', fmt(res.ok), fmt(N), Math.round(res.ms)) : '&nbsp;';
  }
  const button = $('#solve');
  const run = async () => {
    button.disabled = true; button.textContent = t('solving');
    const seed = (crypto.getRandomValues(new Uint32Array(1))[0] % 1e6) + 1;
    const out = [];
    for (const card of cards) { const res = await work('eliminate', { n: N, noise: +card.dataset.noise, seed }); out.push(res); drawCard(card, res); }
    last.solved = out;
    button.disabled = false; button.textContent = t('solve');
  };
  button.addEventListener('click', run);

  // ---- trying every secret
  const body = $('#ladder tbody'), rows = [], FIRST = 11;
  let rate = 0, top = FIRST;
  const maxLog = Math.log10(5 ** 15);
  function row(n) {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td>${n}</td><td>${fmt(5 ** n)}</td><td class="t">…</td><td class="bar"><i></i></td>`;
    $('i', tr).style.width = `${(100 * n * Math.log10(5)) / maxLog}%`;
    body.append(tr); rows[n] = tr;
    return tr;
  }
  const mlkem = document.createElement('tr');
  mlkem.className = 'far';
  function writeLadder() {
    const e = N * Math.log10(5);
    mlkem.innerHTML = `<td>${N} <small>${t('mlkem_row')}</small></td><td>5<sup>${N}</sup> ≈ 10<sup>${Math.round(e)}</sup></td><td class="t">${rate ? t('years', Math.round(e - Math.log10(rate) - Math.log10(3.15576e7))) : '…'}</td><td class="bar"><i></i><span>→</span></td>`;
    $('#rate').textContent = t('rate', fmt(Math.round((rate || 3e8) / 1e6) * 1e6));
    $('#rate').style.visibility = rate ? '' : 'hidden'; // its place is kept until there is something to say
    $('#more').textContent = t('more', top + 1);
    const { secret, limit } = plateLimit();
    $('#plate-note').textContent = t('plate_note', limit); $('#plate-note').dataset.secret = secret;
    $('#best').innerHTML = t('best');
  }
  async function measure(n) {
    const tr = rows[n] ?? row(n);
    body.append(mlkem); // always the last row
    $('.t', tr).textContent = t('trying');
    const res = await work('brute', { n, seed: 1000 + n }, ({ done, ms }) => { $('.t', tr).textContent = `${Math.round((100 * done) / 5 ** n)}% · ${(ms / 1000).toFixed(1)} s`; });
    $('.t', tr).textContent = res.ms < 0.1 ? '< 0.1 ms' : res.ms < 1000 ? `${res.ms < 10 ? res.ms.toFixed(1) : Math.round(res.ms)} ms` : `${(res.ms / 1000).toFixed(1)} s`;
    tr.dataset.right = res.right && res.found === 1 ? '1' : '0';
    if (res.ms > 50) rate = res.tries / (res.ms / 1000);
    top = Math.max(top, n);
    writeLadder();
    return res;
  }
  $('#more').addEventListener('click', async () => {
    $('#more').disabled = true;
    await measure(top + 1);
    $('#more').disabled = top >= 15;
  });
  page.listeners.add((what) => { if (what === 'lang') writeLadder(); if (what === 'theme' || what === 'lang') cards.forEach((c, i) => drawCard(c, last.solved?.[i])); });
  page.listeners.add((what) => { if (what === 'limit') writeLadder(); });
  new ResizeObserver(() => cards.forEach((c, i) => drawCard(c, last.solved?.[i]))).observe(cards[0]);

  for (let n = 1; n <= FIRST; n++) row(n);
  body.append(mlkem);
  writeLadder();
  cards.forEach((c) => drawCard(c, null));
  $('#more').disabled = true;
  return async () => { await run(); for (let n = 1; n <= FIRST; n++) await measure(n); $('#more').disabled = false; };
}
