import { strings } from './strings.mjs';
import { START, startPlates } from './duo.mjs';
import { mountSpearChapter } from './chapter-spear.mjs';
import { mountShield } from './lwe.mjs';
import { mountExam } from './exam.mjs';
import { mountSign } from './sign.mjs';

export const page = {
  lang: document.documentElement.lang === 'en' ? 'en' : 'zh',
  listeners: new Set(),
  emit(what, data) { for (const f of this.listeners) f(what, data); },
};
// A word joiner keeps ML-KEM and its relatives from breaking at the hyphen.
export const t = (key, ...args) => { const s = strings[page.lang][key]; return (typeof s === 'function' ? s(...args) : s).replace(/\b(ML|SLH)-(?=KEM|DSA)/g, '$1-\u2060'); };

function speak() {
  document.documentElement.lang = page.lang === 'en' ? 'en' : 'zh-CN';
  for (const n of document.querySelectorAll('[data-t]')) n.innerHTML = t(n.dataset.t);
  for (const n of document.querySelectorAll('[data-t-label]')) n.setAttribute('aria-label', t(n.dataset.tLabel));
  document.title = `${t('name')} · QuantumVista · QShield`;
  document.documentElement.classList.remove('translating');
}
const keep = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private window */ } };
document.getElementById('lang').addEventListener('click', () => {
  page.lang = page.lang === 'en' ? 'zh' : 'en'; keep('lang', page.lang);
  const u = new URL(location.href); u.searchParams.delete('lang'); history.replaceState(null, '', u);
  speak(); page.emit('lang');
});
const isDark = () => (document.documentElement.dataset.theme ?? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')) === 'dark';
document.getElementById('theme').addEventListener('click', () => {
  const next = isDark() ? 'light' : 'dark';
  document.documentElement.dataset.theme = next; keep('theme', next);
  page.emit('theme');
});
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => page.emit('theme'));

/** Start a chapter's engine when the chapter comes near the screen. */
function soon(id, start) {
  const node = document.getElementById(id);
  const io = new IntersectionObserver((entries) => {
    if (!entries.some((e) => e.isIntersecting)) return;
    io.disconnect();
    start().catch((e) => { console.error(e); node.dataset.broken = '1'; });
  }, { rootMargin: '600px 0px' });
  io.observe(node);
}

// Every chapter is laid out at its final size now, so that nothing moves while someone reads.
// The engines answer later and only fill in what is already in place.
speak();
let plates = null;
const spearChapter = mountSpearChapter({ page, t });
soon('shield', mountShield({ page, t, plateLimit: () => plates?.limit() ?? { secret: START.d, limit: START.limit } }));
soon('exam', mountExam({ page, t }));
soon('sign', mountSign({ page, t }));
plates = await startPlates({ page, t });
spearChapter(plates);
