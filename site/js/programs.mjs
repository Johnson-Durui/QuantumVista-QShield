// The way into the two programs: what each does, one command, one real output.
const $ = (s, root = document) => root.querySelector(s);
export async function startPrograms({ page, t }) {
  let data = [];
  try { data = await (await fetch(new URL('../data/programs.json', import.meta.url))).json(); } catch { /* shown without output */ }
  const box = $('#program-cards');
  const render = () => {
    box.innerHTML = data.map((p) => `<article class="program">
      <h3>${t(`${p.key}_name`)}</h3><p>${t(`${p.key}_what`)}</p>
      <pre class="cmd"><code>${p.cmd.map((c) => c.replace(/&/g, '&amp;').replace(/</g, '&lt;')).join('\n')}</code></pre>
      ${p.output ? `<figure class="shot"><pre>${p.output.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</pre><figcaption>${t('shot_note', p.when)}</figcaption></figure>` : ''}
      <p class="more"><a href="${p.href}">${p.link}</a></p></article>`).join('');
  };
  page.listeners.add((what) => { if (what === 'lang') render(); });
  render();
}
