// The spear chapter: the curve with the hops from G to the public key, the simulator's own
// numbers, and the published estimates for real keys.
import { CURVE } from './duo.mjs';
import { estimates, rsa } from './estimates.mjs';

const NS = 'http://www.w3.org/2000/svg';
const el = (name, attrs = {}, parent) => { const n = document.createElementNS(NS, name); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); parent?.append(n); return n; };
const $ = (s, root = document) => root.querySelector(s);

/** Lays out the chapter and returns the function that takes over the plates' curve and result. */
export function mountSpearChapter({ page, t }) {
  const svg = $('#curve'), S = 20, P = CURVE.p, X = (x) => x * S, Y = (y) => (P - 1 - y) * S;
  let state = null, walk = null, curve = null;

  function draw() {
    svg.replaceChildren();
    const W = (P - 1) * S;
    el('rect', { x: -10, y: -10, width: W + 20, height: W + 20, class: 'frame' }, svg);
    let grid = '';
    for (let i = 0; i < P; i += 6) grid += `M${X(i)} ${W + 10}v8M-10 ${Y(i)}h-8`;
    el('path', { d: grid, class: 'axis' }, svg);
    for (const [v, x, y, a] of [[0, X(0), W + 46, 'middle'], [42, X(42), W + 46, 'middle']]) el('text', { x, y, 'text-anchor': a, class: 'tick' }, svg).textContent = v;
    el('text', { x: -26, y: Y(0) + 9, 'text-anchor': 'end', class: 'tick' }, svg).textContent = 0;
    el('text', { x: -26, y: Y(42) + 9, 'text-anchor': 'end', class: 'tick' }, svg).textContent = 42;
    el('text', { x: W / 2, y: W + 46, 'text-anchor': 'middle', class: 'tick' }, svg).textContent = 'x';
    el('text', { x: -26, y: W / 2 + 9, 'text-anchor': 'end', class: 'tick' }, svg).textContent = 'y';
    const hidden = !state || state.hidden;
    if (!hidden && walk) {
      const pts = walk.slice(0, state.d).filter(Boolean);
      el('path', { d: `M${pts.map(([x, y]) => `${X(x)} ${Y(y)}`).join('L')}`, class: 'hops' }, svg);
    }
    if (!curve) return;
    for (const [x, y] of curve.points) el('circle', { cx: X(x), cy: Y(y), r: 8.5, class: 'pt' }, svg);
    const ring = ([x, y], cls, label, dx = 18) => {
      el('circle', { cx: X(x), cy: Y(y), r: 17, class: cls }, svg);
      const right = X(x) < W - 160;
      el('text', { x: X(x) + (right ? dx + 6 : -dx - 6), y: Y(y) + 9, 'text-anchor': right ? 'start' : 'end', class: `label ${cls}` }, svg).textContent = label;
    };
    ring(curve.G, 'g', t('g'));
    if (state?.Q) ring(state.Q, 'q', `${t('q')}${hidden ? '' : ` = ${state.d}G`}`);
    $('#curve-cap').textContent = hidden ? '' : t('fig_curve', state.d);
    svg.setAttribute('aria-label', $('#curve-cap').textContent || t('s1'));
  }
  function facts() {
    const r = state?.res;
    $('#facts').textContent = r ? t('facts', r.qubits, (r.M * r.M).toLocaleString('en-US'), Math.max(1, Math.round(r.ms)), r.single, r.assisted)
      : t('facts', '…', '…', '…', null, null);
  }
  function papers() {
    const head = `<thead><tr><th>${t('th_year')}</th><th>${t('th_who')}</th><th>${t('th_target')}</th><th>${t('th_cost')}</th><th>${t('th_if')}</th></tr></thead>`;
    const row = (e, target = true) => `<tr><td>${e.year}</td><td><a href="${e.url}">${e.who}</a></td><td>${target ? e.target[page.lang] : ''}</td><td>${e.cost[page.lang]}</td><td>${e.if[page.lang].replace(/ (?=[µn]s)/g, '\u00a0')}</td></tr>`;
    $('#papers').innerHTML = `${head}<tbody>${estimates.map((e) => row(e)).join('')}</tbody><tbody class="rsa"><tr><th colspan="5">${t('rsa_h')}</th></tr>${rsa.map((e) => row(e, false)).join('')}</tbody>`;
  }
  page.listeners.add((what, s) => {
    if (what === 'plates') { state = s; draw(); facts(); }
    if (what === 'lang') { draw(); facts(); papers(); }
    if (what === 'theme') draw();
  });
  papers(); draw(); facts();
  return (plates) => {
    ({ curve, hops: walk } = plates);
    state = { d: plates.start, Q: walk[plates.start - 1], hidden: false, res: null };
    draw(); plates.announce();
  };
}
