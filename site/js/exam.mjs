// The exam chapter: a field of points, one per official test case.
import { connect } from './rpc.mjs';

const $ = (s, root = document) => root.querySelector(s);
const rgb = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
/** How many cases of each family data/cases.json holds: the field is laid out before the file arrives. scripts/test_site.mjs compares the two. */
export const SIZES = { 'ML-KEM': 174, 'ML-DSA': 244, 'SLH-DSA': 60, 'SHA-2': 300, HMAC: 250, 'AES-GCM': 96, X25519: 400, 'secp256k1 ECDSA': 500, 'BIP-340 Schnorr': 27 };
const WHAT = {
  zh: { 'mlkem.keygen': '由种子生成 ML-KEM 密钥对，必须和官方答案逐字节相同', 'mlkem.encaps': '用给定的随机数封装一个共享密钥', 'mlkem.decaps': '解封装，取回共享密钥', 'mlkem.ekcheck': '检查公钥是否合格',
    'mldsa.keygen': '由种子生成 ML-DSA 密钥对', 'mldsa.sign': '签名，必须和官方签名逐字节相同', 'mldsa.verify': '验证一个签名', 'slhdsa.keygen': '由三个种子生成 SLH-DSA 密钥对',
    hash: '计算哈希值', hmac: '计算 HMAC 标签', 'hmac.check': '检查 HMAC 标签', aes_gcm: 'AES-256-GCM 加密和解密', x25519: 'X25519 密钥交换',
    'ecdsa.verify': '验证 secp256k1 上的 ECDSA 签名', 'ecdsa.verify_der': '验证 DER 编码的 secp256k1 ECDSA 签名', 'bip340.sign': 'BIP-340 施诺尔签名，必须和官方签名相同', 'bip340.verify': '验证 BIP-340 施诺尔签名' },
  en: { 'mlkem.keygen': 'derive an ML-KEM key pair from a seed, byte for byte as the official answer', 'mlkem.encaps': 'encapsulate a shared key with the given randomness', 'mlkem.decaps': 'decapsulate and recover the shared key', 'mlkem.ekcheck': 'check that a public key is well formed',
    'mldsa.keygen': 'derive an ML-DSA key pair from a seed', 'mldsa.sign': 'sign, byte for byte as the official signature', 'mldsa.verify': 'verify a signature', 'slhdsa.keygen': 'derive an SLH-DSA key pair from three seeds',
    hash: 'compute a hash', hmac: 'compute an HMAC tag', 'hmac.check': 'check an HMAC tag', aes_gcm: 'AES-256-GCM encryption and decryption', x25519: 'X25519 key exchange',
    'ecdsa.verify': 'verify an ECDSA signature on secp256k1', 'ecdsa.verify_der': 'verify a DER-encoded ECDSA signature on secp256k1', 'bip340.sign': 'BIP-340 Schnorr signature, equal to the official one', 'bip340.verify': 'verify a BIP-340 Schnorr signature' },
};

/** Lays out the field and returns the function that loads the cases. */
export function mountExam({ page, t }) {
  let worker = null;
  const work = (...a) => (worker ??= connect(new URL('./worker-exam.mjs', import.meta.url)))(...a);
  const box = $('#field'), cv = $('canvas', box), panel = $('#case');
  let list = [...Object.entries(SIZES).flatMap(([suite, n]) => Array.from({ length: n }, () => ({ suite, expect: 'valid' }))), { corrupted: true }];
  let loaded = null, state = new Uint8Array(list.length), layout = null, picked = -1, totals = null, running = false;

  const load = () => (loaded ??= (async () => { list = await work('list'); state = new Uint8Array(list.length); place(); draw(); write(); })());
  function place() {
    const W = box.clientWidth, pitch = W < 520 ? 8 : 10, cols = Math.floor(W / pitch), label = 26;
    const pos = new Float32Array(2 * list.length), heads = [];
    let y = 0;
    const groups = [...Object.keys(SIZES), 'corrupted'];
    for (const g of groups) {
      const members = list.map((c, i) => [c, i]).filter(([c]) => (g === 'corrupted' ? c.corrupted : c.suite === g && !c.corrupted));
      heads.push({ y: y + 17, text: g === 'corrupted' ? '✕' : g, n: members.length });
      y += label;
      members.forEach(([, i], k) => { pos[2 * i] = (k % cols + 0.5) * pitch; pos[2 * i + 1] = y + ((k / cols | 0) + 0.5) * pitch; });
      y += Math.ceil(members.length / cols) * pitch + 10;
    }
    layout = { pos, heads, pitch, W, H: y };
  }
  function draw() {
    const { pos, heads, pitch, W, H } = layout, dpr = Math.min(devicePixelRatio || 1, 2);
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); cv.style.height = `${H}px`;
    const g = cv.getContext('2d'); g.scale(dpr, dpr);
    const ink = `rgb(${rgb('--ink-rgb')})`, faint = `rgb(${rgb('--ink-rgb')} / .18)`, red = `rgb(${rgb('--red-rgb')})`, sub = getComputedStyle(document.documentElement).getPropertyValue('--ink-3');
    g.font = `500 13px ${getComputedStyle(document.body).fontFamily}`; g.fillStyle = sub; g.textBaseline = 'alphabetic';
    for (const h of heads) g.fillText(`${h.text}  ${h.n.toLocaleString('en-US')}`, 0, h.y);
    const r = pitch * 0.3;
    for (let i = 0; i < list.length; i++) {
      const x = pos[2 * i], y = pos[2 * i + 1], s = state[i], c = list[i];
      g.beginPath();
      if (s === 0) { g.fillStyle = faint; g.arc(x, y, r * 0.75, 0, 7); g.fill(); }
      else if (s === 2) { g.strokeStyle = red; g.lineWidth = 1.6; g.moveTo(x - r, y - r); g.lineTo(x + r, y + r); g.moveTo(x + r, y - r); g.lineTo(x - r, y + r); g.stroke(); }
      else if (c.expect === 'valid') { g.fillStyle = ink; g.arc(x, y, r, 0, 7); g.fill(); }
      else { g.strokeStyle = ink; g.lineWidth = 1.2; g.arc(x, y, r * 0.86, 0, 7); g.stroke(); }
      if (i === picked) { g.beginPath(); g.strokeStyle = red; g.lineWidth = 1.5; g.arc(x, y, pitch * 0.62, 0, 7); g.stroke(); }
    }
  }
  function write() {
    let pass = 0, fail = 0, done = 0;
    for (const s of state) { if (s) done++; if (s === 1) pass++; if (s === 2) fail++; }
    $('#tally').textContent = t('tally', done.toLocaleString('en-US'), list.length.toLocaleString('en-US'), pass.toLocaleString('en-US'), fail, totals ? (totals.ms / 1000).toFixed(1) : null);
    $('#run').textContent = totals ? t('rerun') : t('run');
  }
  const DETAIL = {
    zh: [[/^result differs from the official one$/, '结果和官方答案不同'], [/^accepted an invalid input$/, '接受了本该拒绝的输入'], [/^refused a valid input: (.*)$/, '拒绝了本该接受的输入：$1'], [/^refused: (.*)$/, '拒绝：$1']],
    en: [],
  };
  const say = (d) => { for (const [re, to] of DETAIL[page.lang]) if (re.test(d)) return d.replace(re, to); return d; };
  const short = (h) => (!h ? '—' : h.startsWith('sha256:') ? `${h.slice(7, 23)}… (${t('sha')})` : h.length > 96 ? `${h.slice(0, 96)}… (${h.length / 2} B)` : h || '—');
  async function show(i) {
    await load();
    picked = i; draw();
    const { c, r } = await work('detail', { i });
    const lang = page.lang, rows = [];
    const add = (k, v, cls = '') => rows.push(`<dt>${t(k)}</dt><dd class="${cls}">${v}</dd>`);
    if (c.corrupted) rows.push(`<p class="warn">${t('corrupted')}</p>`);
    add('c_source', `${c.src} · <code>${c.id.replace(/^corrupted\//, '')}</code>`);
    add('c_alg', `${c.param}${c.fn ? ` · ${c.fn}` : ''}`);
    add('c_what', `${WHAT[lang][c.op] ?? c.op}${lang === 'zh' ? '，' : '; '}${t(`c_${c.expect}`)}${lang === 'zh' ? '。' : '.'}${c.about ? `<br><span class="quote">“${c.about.replace(/</g, '&lt;')}”</span>` : ''}`);
    add('c_in', Object.entries(c.in).map(([k, v]) => `<span class="k">${k}</span> <code>${short(String(v))}</code>`).join('<br>'));
    if (c.out && Object.keys(c.out).length) add('c_want', Object.entries(c.out).map(([k, v]) => `<span class="k">${k}</span> <code>${short(String(v))}</code>`).join('<br>'));
    add('c_got', r ? `${r.status === 'pass' ? t('c_pass') : t('c_fail')}${r.detail ? ` · ${say(r.detail)}` : ''}` : t('c_wait'), r?.status === 'fail' ? 'bad' : '');
    panel.innerHTML = `<dl>${rows.join('')}</dl>`;
  }
  function hit(e) {
    const b = cv.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top, { pos, pitch } = layout;
    let best = -1, bd = (pitch * 0.9) ** 2;
    for (let i = 0; i < list.length; i++) { const d = (pos[2 * i] - x) ** 2 + (pos[2 * i + 1] - y) ** 2; if (d < bd) { bd = d; best = i; } }
    return best;
  }
  cv.addEventListener('click', (e) => { const i = hit(e); if (i >= 0) show(i); });
  cv.addEventListener('keydown', (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 10, ArrowUp: -10, End: 1e9, Home: -1e9 }[e.key];
    if (step == null) return;
    e.preventDefault(); show(Math.max(0, Math.min(list.length - 1, (picked < 0 ? 0 : picked + step))));
  });
  $('#run').addEventListener('click', async () => {
    if (running) return;
    running = true; $('#run').disabled = true;
    await load();
    state.fill(0); totals = null; draw(); write();
    let frame = 0;
    totals = await work('run', {}, ({ batch }) => {
      for (let k = 0; k < batch.length; k += 2) state[batch[k]] = batch[k + 1];
      cancelAnimationFrame(frame); frame = requestAnimationFrame(() => { draw(); write(); });
    });
    draw(); write();
    if (picked < 0) show(list.length - 1); else show(picked);
    running = false; $('#run').disabled = false;
  });
  page.listeners.add((what) => { if (what === 'theme' || what === 'lang') { draw(); write(); if (picked >= 0) show(picked); } });
  new ResizeObserver(() => { if (box.clientWidth !== layout.W) { place(); draw(); } }).observe(box);
  place(); draw(); write();
  return load;
}
