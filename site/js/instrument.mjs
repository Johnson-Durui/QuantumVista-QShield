// The instruments laid on a plate: the ruler, the dial for the secret, the slider for the noise.
// They only report what the visitor does; what it means is worked out elsewhere.
const NS = 'http://www.w3.org/2000/svg';
const el = (name, attrs = {}, parent) => {
  const n = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  parent?.append(n);
  return n;
};
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

/** A transparent ruler that turns about the middle of the plate and catches on bright spots. */
export class Ruler {
  constructor(svg, { onPlace } = {}) {
    this.svg = svg; this.onPlace = onPlace ?? (() => {});
    this.spots = []; this.r = 31; this.pos = null; this.target = null;
    svg.setAttribute('viewBox', '-500 -500 1000 1000');
    this.grid = el('g', { class: 'grid' }, svg);
    this.body = el('g', { class: 'ruler' }, svg);
    this.legs = el('g', { class: 'legs' }, svg);
    this.marks = el('g', { class: 'marks' }, svg);
    this.knob = el('g', { class: 'knob', tabindex: '0', role: 'button' }, svg);
    el('circle', { class: 'hit', r: 62 }, this.knob);
    el('circle', { class: 'ring', r: 17 }, this.knob);
    svg.addEventListener('pointerdown', (e) => this.#down(e));
    this.knob.addEventListener('keydown', (e) => this.#key(e));
  }

  setGrid(r) {
    this.r = r; this.step = 1000 / r;
    this.grid.replaceChildren();
    el('path', { d: 'M-500 0H-14M14 0H500M0-500V-14M0 14V500', class: 'cross' }, this.grid);
    el('circle', { r: 14, class: 'beam' }, this.grid);
    let d = '';
    for (let i = -((r - 1) >> 1); i <= (r - 1) >> 1; i++) {
      const p = (i * this.step).toFixed(2), long = i % 5 === 0 ? 14 : 8;
      d += `M${p} 500v${-long}M${p}-500v${long}M-500 ${p}h${long}M500 ${p}h${-long}`;
    }
    el('path', { d, class: 'ticks' }, this.grid);
  }

  /** Spots the ruler can catch on: [{x, y}] in steps from the middle. */
  setSpots(spots) {
    this.spots = spots.filter((s) => s.x || s.y);
    this.svg.classList.toggle('blank', !this.spots.length);
  }

  place(x, y, { animate = true } = {}) {
    const to = { x, y };
    this.target = to;
    this.svg.classList.remove('idle');
    if (!this.pos || !animate || still()) { this.pos = { ...to }; this.#draw(); return; }
    const from = { ...this.pos }, t0 = performance.now();
    cancelAnimationFrame(this.raf);
    const tick = (t) => {
      const k = Math.min(1, (t - t0) / 240), q = 1 - (1 - k) ** 3;
      this.pos = { x: from.x + (to.x - from.x) * q, y: from.y + (to.y - from.y) * q };
      this.#draw(k < 1);
      if (k < 1) this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  }

  clear() {
    cancelAnimationFrame(this.raf); this.pos = this.target = null;
    for (const g of [this.body, this.legs, this.marks]) g.replaceChildren();
    this.svg.classList.add('idle');
  }

  /** Font size and line weights in CSS pixels, whatever size the plate has. */
  fit(cssSize) { this.px = 1000 / cssSize; this.svg.style.setProperty('--px', this.px); if (this.pos) this.#draw(); }

  #draw(moving = false) {
    const { step, px = 1.7 } = this, { x, y } = this.pos;
    const X = x * step, Y = -y * step, len = Math.hypot(X, Y) || 1, ux = X / len, uy = Y / len;
    const deg = (Math.atan2(uy, ux) * 180) / Math.PI;
    // The body lies on the far side of the two legs.
    const side = X * Y < 0 ? -1 : 1, W = 34 * px, L = 556;
    this.body.replaceChildren();
    const g = el('g', { transform: `rotate(${deg.toFixed(3)})` }, this.body);
    el('rect', { x: -L, y: side < 0 ? -W : 0, width: 2 * L, height: W, rx: 2.5 * px, class: 'body' }, g);
    let d = '';
    for (let i = 1; i * step < L - 8; i++) for (const s of [-1, 1]) d += `M${(s * i * step).toFixed(2)} 0v${(side * (i % 5 === 0 ? 11 : 6) * px).toFixed(2)}`;
    el('path', { d, class: 'scale' }, g);
    el('path', { d: `M${-L} 0H${L}`, class: 'edge' }, g);

    this.legs.replaceChildren();
    const sx = Math.sign(X) || 1, sy = Math.sign(Y) || 1;
    el('path', { d: `M0 0H${X.toFixed(2)}V${Y.toFixed(2)}`, class: 'leg' }, this.legs);
    if (!moving) {
      let t = '';
      for (let i = 1; i <= Math.abs(x); i++) t += `M${(sx * i * step).toFixed(2)} ${(-4 * px).toFixed(2)}v${(8 * px).toFixed(2)}`;
      for (let i = 1; i <= Math.abs(y); i++) t += `M${(X - 4 * px).toFixed(2)} ${(sy * i * step).toFixed(2)}h${(8 * px).toFixed(2)}`;
      el('path', { d: t, class: 'steps' }, this.legs);
      const size = 17 * px, off = 15 * px;
      if (x) el('text', { x: X / 2, y: -sy * off + size * 0.36, 'font-size': size }, this.legs).textContent = Math.abs(x);
      if (y) el('text', { x: X + sx * off, y: Y / 2 + size * 0.36, 'font-size': size, 'text-anchor': sx > 0 ? 'start' : 'end' }, this.legs).textContent = Math.abs(y);
    }
    // every spot on the ruler's edge
    this.marks.replaceChildren();
    if (!moving) for (const s of this.spots) {
      if (Math.abs(s.x * y - s.y * x) < 1e-6 && !(s.x === x && s.y === y)) el('circle', { cx: s.x * step, cy: -s.y * step, r: 9 * px }, this.marks);
    }
    this.knob.setAttribute('transform', `translate(${X.toFixed(2)} ${Y.toFixed(2)})`);
  }

  #at(e) {
    const b = this.svg.getBoundingClientRect();
    return { x: ((e.clientX - b.left) / b.width - 0.5) * this.r, y: -((e.clientY - b.top) / b.height - 0.5) * this.r };
  }
  nearest(p) {
    let best = null, bd = Infinity;
    for (const s of this.spots) { const d = (s.x - p.x) ** 2 + (s.y - p.y) ** 2; if (d < bd) { bd = d; best = s; } }
    return best;
  }
  #pick(s) { if (!s || (this.target && s.x === this.target.x && s.y === this.target.y)) return; this.place(s.x, s.y); this.onPlace(s); }
  #down(e) {
    if (e.button || !this.spots.length) return;
    const start = { x: e.clientX, y: e.clientY }, onKnob = this.knob.contains(e.target);
    if (onKnob || e.pointerType === 'mouse') {
      e.preventDefault();
      this.svg.setPointerCapture(e.pointerId);
      this.svg.classList.add('held');
      if (!onKnob) this.#pick(this.nearest(this.#at(e)));
      const move = (ev) => this.#pick(this.nearest(this.#at(ev)));
      const up = () => { this.svg.removeEventListener('pointermove', move); this.svg.classList.remove('held'); };
      this.svg.addEventListener('pointermove', move);
      this.svg.addEventListener('pointerup', up, { once: true });
      this.svg.addEventListener('pointercancel', up, { once: true });
    } else { // touch away from the knob: a tap moves the ruler, a drag scrolls the page
      this.svg.addEventListener('pointerup', (ev) => {
        if (Math.hypot(ev.clientX - start.x, ev.clientY - start.y) < 10) this.#pick(this.nearest(this.#at(ev)));
      }, { once: true });
    }
  }
  #key(e) {
    const dir = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (!dir || !this.target) return;
    e.preventDefault();
    let best = null, bd = Infinity;
    for (const s of this.spots) {
      const dx = s.x - this.target.x, dy = s.y - this.target.y, along = dx * dir[0] + dy * dir[1], across = Math.abs(dx * dir[1]) + Math.abs(dy * dir[0]);
      if (along <= 0 || across > along * 1.2) continue;
      const d = along + 1.6 * across;
      if (d < bd) { bd = d; best = s; }
    }
    this.#pick(best);
  }
}

/** A numbered wheel behind a red index line. onTurn gets every in-between value, onSet the whole number it stops at. */
export class Dial {
  constructor(root, { min = 1, max = 30, value = 12, onTurn, onSet }) {
    this.root = root; this.onTurn = onTurn; this.onSet = onSet; this.v = value;
    this.strip = root.querySelector('.strip');
    root.addEventListener('pointerdown', (e) => this.#down(e));
    root.addEventListener('keydown', (e) => this.#key(e));
    root.addEventListener('wheel', (e) => { if (Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return; e.preventDefault(); this.#go(this.v + e.deltaX / this.gap); clearTimeout(this.wt); this.wt = setTimeout(() => this.#settle(), 120); }, { passive: false });
    new ResizeObserver(() => this.#paint()).observe(root);
    this.setRange(min, max, value);
  }
  setRange(min, max, value) {
    this.min = min; this.max = max; this.v = this.whole = value;
    this.strip.replaceChildren(...Array.from({ length: max - min + 1 }, (_, i) => { const s = document.createElement('span'); s.textContent = i + min; return s; }));
    this.root.setAttribute('aria-valuemin', min); this.root.setAttribute('aria-valuemax', max);
    this.#paint();
  }
  /** Set without telling anybody. */
  show(value) { this.v = this.whole = value; this.#paint(); }
  hide(on) { this.root.classList.toggle('covered', on); }
  #paint() {
    this.gap = this.strip.firstElementChild?.offsetWidth || 46;
    const mid = this.root.clientWidth / 2;
    this.strip.style.transform = `translateX(${(mid - (this.v - this.min + 0.5) * this.gap).toFixed(2)}px)`;
    const near = Math.round(this.v) - this.min;
    if (near !== this.lit) { this.strip.children[this.lit]?.classList.remove('on'); this.lit = near; }
    this.strip.children[near]?.classList.add('on');
    this.root.setAttribute('aria-valuenow', Math.round(this.v));
  }
  #go(v) { this.v = Math.max(this.min - 0.35, Math.min(this.max + 0.35, v)); this.#paint(); this.onTurn?.(Math.max(this.min, Math.min(this.max, this.v))); }
  #settle(to = Math.round(this.v)) {
    to = Math.max(this.min, Math.min(this.max, to));
    cancelAnimationFrame(this.raf);
    const from = this.v, t0 = performance.now(), T = still() ? 1 : 170 + 26 * Math.min(10, Math.abs(to - from));
    const tick = (t) => {
      const k = Math.min(1, Math.max(0, (t - t0) / T));
      if (k < 1) { this.#go(from + (to - from) * (1 - (1 - k) ** 3)); this.raf = requestAnimationFrame(tick); return; }
      this.v = to; this.#paint();
      if (to !== this.whole || this.moved) { this.whole = to; this.moved = false; this.onSet?.(to); }
    };
    this.raf = requestAnimationFrame(tick);
  }
  /** Turn to a value the way a hand would. */
  turnTo(v) { this.moved = true; this.#settle(v); }
  #down(e) {
    if (e.button) return;
    cancelAnimationFrame(this.raf);
    this.root.setPointerCapture(e.pointerId);
    this.root.classList.add('held');
    this.root.focus({ preventScroll: true });
    const x0 = e.clientX, v0 = this.v;
    let last = { x: x0, t: e.timeStamp }, speed = 0, travelled = 0;
    const move = (ev) => {
      const dt = Math.max(1, ev.timeStamp - last.t);
      speed = 0.7 * ((ev.clientX - last.x) / dt) + 0.3 * speed;
      travelled = Math.max(travelled, Math.abs(ev.clientX - x0));
      last = { x: ev.clientX, t: ev.timeStamp };
      this.moved = true;
      this.#go(v0 - (ev.clientX - x0) / this.gap);
    };
    const up = (ev) => {
      this.root.removeEventListener('pointermove', move);
      this.root.classList.remove('held');
      if (travelled < 4 && ev.type === 'pointerup') { // a click on a number turns to it
        const b = this.root.getBoundingClientRect();
        this.moved = true;
        this.#settle(Math.round(this.v + (ev.clientX - b.left - b.width / 2) / this.gap));
      } else this.#settle(Math.round(this.v - (speed * 110) / this.gap));
    };
    this.root.addEventListener('pointermove', move);
    this.root.addEventListener('pointerup', up, { once: true });
    this.root.addEventListener('pointercancel', up, { once: true });
  }
  #key(e) {
    const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 5, PageDown: -5 }[e.key];
    const to = step ? this.whole + step : e.key === 'Home' ? this.min : e.key === 'End' ? this.max : null;
    if (to == null) return;
    e.preventDefault(); this.moved = true; this.#settle(to);
  }
}

/** The noise slider. Its track is a row of points on a straight line; the setting pushes them off it. */
export class Nudge {
  constructor(root, { max = 15, value = 0, errors, onChange }) {
    this.root = root; this.max = max; this.v = value; this.errors = errors; this.onChange = onChange;
    this.svg = root.querySelector('svg');
    root.addEventListener('pointerdown', (e) => {
      if (e.button) return;
      root.setPointerCapture(e.pointerId); root.classList.add('held'); root.focus({ preventScroll: true });
      const move = (ev) => this.#set(this.#from(ev));
      move(e);
      root.addEventListener('pointermove', move);
      const up = () => { root.removeEventListener('pointermove', move); root.classList.remove('held'); };
      root.addEventListener('pointerup', up, { once: true }); root.addEventListener('pointercancel', up, { once: true });
    });
    root.addEventListener('keydown', (e) => {
      const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 5, PageDown: -5 }[e.key];
      const to = step ? this.v + step : e.key === 'Home' ? 0 : e.key === 'End' ? this.max : null;
      if (to == null) return;
      e.preventDefault(); this.#set(to);
    });
    new ResizeObserver(() => this.paint()).observe(root);
    this.setMax(max);
  }
  setMax(max) { this.max = max; this.v = Math.min(this.v, max); this.root.setAttribute('aria-valuemin', 0); this.root.setAttribute('aria-valuemax', max); this.paint(); }
  #from(e) { const b = this.root.getBoundingClientRect(), pad = 16; return Math.round(((e.clientX - b.left - pad) / (b.width - 2 * pad)) * this.max); }
  #set(v) { v = Math.max(0, Math.min(this.max, v)); if (v === this.v) return; this.v = v; this.paint(); this.onChange?.(v); }
  show(v) { this.v = v; this.paint(); }
  paint() {
    const W = this.root.clientWidth, H = this.root.clientHeight, pad = 16;
    if (!W) return;
    this.svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    this.svg.replaceChildren();
    const n = Math.floor((W - 2 * pad) / 11), mid = H * 0.44, amp = H * 0.34;
    const whole = Math.round(this.v), e = whole ? this.errors(whole, n + 1) : new Array(n + 1).fill(0);
    el('path', { d: `M${pad} ${mid}H${W - pad}`, class: 'true-line' }, this.svg);
    for (let i = 0; i <= n; i++) el('circle', { cx: (pad + (i * (W - 2 * pad)) / n).toFixed(1), cy: (mid - (e[i] / this.max) * amp).toFixed(1), r: 2.1 }, this.svg);
    let d = '';
    for (let i = 0; i <= this.max; i++) d += `M${(pad + (i * (W - 2 * pad)) / this.max).toFixed(1)} ${H - 1}v${i % 5 === 0 ? -8 : -5}`;
    el('path', { d, class: 'ticks' }, this.svg);
    const x = pad + (this.v * (W - 2 * pad)) / this.max;
    el('path', { d: `M${x.toFixed(1)} 2V${H}`, class: 'index' }, this.svg);
    el('path', { d: `M${(x - 7).toFixed(1)} ${H}h14l-7-11z`, class: 'grip' }, this.svg);
    this.root.setAttribute('aria-valuenow', whole);
  }
}
