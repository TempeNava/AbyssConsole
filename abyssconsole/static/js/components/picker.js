// Pick a file from the Downloads folder on the laptop. Add files by upload or by pasting a link.
import { get, post, upload } from '../api.js';
import { h, clear, bytes, attempt, toast } from '../ui.js';

const ACCEPT = { zip: '.zip', world: '.tar.gz,.tgz', mod: '.jar' };

// options: { kind: 'zip'|'world'|'mod', multiple: false }
// Returns { el, value() } where value() is the chosen name (or array of names when multiple).
export function picker({ kind, multiple = false }) {
  const chosen = new Set();
  const list = h('div', { class: 'list', role: multiple ? 'group' : 'radiogroup' });
  const status = h('div', { class: 'hint', style: 'padding:0 12px 8px' });
  const link = h('input', { type: 'url', placeholder: 'Or paste a download link' });

  async function load() {
    const files = await get(`/api/files?kind=${kind}`).catch(() => []);
    for (const name of [...chosen]) if (!files.some((f) => f.name === name)) chosen.delete(name);
    clear(list).append(...(files.length ? files : [null]).map((f) => !f
      ? h('div', { class: 'empty' }, 'No files yet. Upload one or paste a link.')
      : h('div', { class: 'opt', role: multiple ? 'checkbox' : 'radio', tabindex: 0, 'aria-checked': String(chosen.has(f.name)),
          onclick: () => toggle(f.name), onkeydown: (e) => (e.key === ' ' || e.key === 'Enter') && (e.preventDefault(), toggle(f.name)) },
        h('span', null, f.name), h('span', null, bytes(f.size)))));
  }
  function toggle(name) {
    if (chosen.has(name)) chosen.delete(name);
    else { if (!multiple) chosen.clear(); chosen.add(name); }
    list.querySelectorAll('.opt').forEach((o) => o.setAttribute('aria-checked', String(chosen.has(o.firstChild.textContent))));
  }

  const file = h('input', { type: 'file', accept: ACCEPT[kind], multiple, hidden: true, onchange: async () => {
    for (const f of file.files) {
      status.textContent = `Uploading ${f.name}...`;
      const ok = await attempt(() => upload(f, kind, (p) => { status.textContent = `Uploading ${f.name}: ${Math.round(p * 100)}%`; }));
      if (ok) { chosen.add(f.name); if (!multiple) for (const c of [...chosen]) if (c !== f.name) chosen.delete(c); }
    }
    status.textContent = '';
    file.value = '';
    load();
  } });

  const el = h('div', { class: 'picker' }, list,
    h('div', { class: 'tools' }, file, h('button', { class: 'btn small', type: 'button', onclick: () => file.click() }, 'Upload from this computer'),
      link, h('button', { class: 'btn small', type: 'button', onclick: async () => {
        if (!link.value.trim()) return;
        const ok = await attempt(() => post('/api/download', { url: link.value }), 'Download started. Watch the task list, then pick the file.');
        if (ok) { link.value = ''; setTimeout(load, 3000); }
      } }, 'Download')),
    status);
  load();
  window.addEventListener('jobs-finished', () => el.isConnected && load());
  return { el, reload: load, value: () => (multiple ? [...chosen] : [...chosen][0] || '') };
}
