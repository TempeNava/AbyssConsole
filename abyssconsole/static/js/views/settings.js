import { post } from '../api.js';
import { h, attempt, toast } from '../ui.js';

export function mount(el, ctx) {
  const key = h('input', { type: 'password', placeholder: ctx.info.cf_key ? 'A key is saved. Paste a new one to replace it.' : 'Paste your CurseForge API key', autocomplete: 'off' });
  const keep = h('input', { type: 'text', value: ctx.info.keep_mods.join(', ') });
  const theme = h('select', { onchange: () => {
    document.documentElement.dataset.theme = theme.value;
    try { localStorage.setItem('theme', theme.value); } catch { /* private mode */ }
  } }, ['auto', 'dark', 'light'].map((t) => h('option', { value: t, selected: (localStorage.getItem('theme') || 'auto') === t }, t[0].toUpperCase() + t.slice(1))));
  theme.addEventListener('change', () => theme.value === 'auto' && (delete document.documentElement.dataset.theme, localStorage.removeItem('theme')));

  el.append(h('div', { class: 'head' }, h('h1', null, 'Settings')),
    h('div', { class: 'stack', style: 'max-width:560px' },
      h('label', { class: 'field' }, h('span', null, 'Theme'), theme),
      h('label', { class: 'field' }, h('span', null, 'CurseForge API key'), key,
        h('span', { class: 'hint' }, 'Needed to create CurseForge servers. Get a free key at console.curseforge.com. It is stored only on this laptop.')),
      h('label', { class: 'field' }, h('span', null, 'Mods kept when a server is updated from a zip'), keep,
        h('span', { class: 'hint' }, 'Part of the jar name, separated by commas. Their jars and configs survive an update.')),
      h('div', null, h('button', { class: 'btn primary', onclick: () => attempt(async () => {
        await post('/api/settings', { cf_key: key.value, keep_mods: keep.value.split(',').map((m) => m.trim()).filter(Boolean) });
        key.value = '';
        ctx.info = await (await fetch('/api/info')).json();
      }, 'Settings saved') }, 'Save')),
      h('div', { class: 'panel' }, h('h3', null, `AbyssConsole ${ctx.info.version}`),
        h('p', { class: 'dim small', style: 'margin-top:6px' }, 'Update with ', h('code', null, 'abyssconsole self-update'), ' and change the password with ', h('code', null, 'abyssconsole passwd'), ' in a terminal on the laptop.'),
        h('p', { class: 'dim small' }, 'Uploads and downloads go to ', h('code', null, ctx.info.downloads), '.'))));
}
