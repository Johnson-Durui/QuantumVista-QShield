import { strings } from './strings.mjs';
import { startPlates } from './duo.mjs';

export const page = {
  lang: document.documentElement.lang === 'en' ? 'en' : 'zh',
  listeners: new Set(),
  emit(what, data) { for (const f of this.listeners) f(what, data); },
};
export const t = (key, ...args) => { const s = strings[page.lang][key]; return typeof s === 'function' ? s(...args) : s; };

function speak() {
  document.documentElement.lang = page.lang === 'en' ? 'en' : 'zh-CN';
  for (const n of document.querySelectorAll('[data-t]')) n.textContent = t(n.dataset.t);
  for (const n of document.querySelectorAll('[data-t-label]')) n.setAttribute('aria-label', t(n.dataset.tLabel));
  document.title = `${t('name')} · QuantumVista · QShield`;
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

/** Start a chapter's code when it comes near the screen. */
function soon(id, start) {
  const node = document.getElementById(id);
  const io = new IntersectionObserver((entries) => {
    if (!entries.some((e) => e.isIntersecting)) return;
    io.disconnect();
    start().catch((e) => { console.error(e); node.dataset.broken = '1'; });
  }, { rootMargin: '600px 0px' });
  io.observe(node);
}

speak();
const plates = await startPlates({ page, t });
const { startSpearChapter } = await import('./chapter-spear.mjs');
startSpearChapter({ page, t, ...plates });
plates.announce();
soon('shield', async () => (await import('./lwe.mjs')).startShield({ page, t, plateNoise: plates.noise }));
soon('exam', async () => (await import('./exam.mjs')).startExam({ page, t }));
soon('sign', async () => (await import('./sign.mjs')).startSign({ page, t }));
soon('programs', async () => (await import('./programs.mjs')).startPrograms({ page, t }));
