import { get, post } from '../api.js';
import { h, clear, attempt, confirmBox } from '../ui.js';

export function mount(el, data, ctx) {
  const url = `/api/servers/${data.name}/configs`;
  let files = [], open = '', original = '';
  let only = ctx.openConfigs; ctx.openConfigs = null; // set by the Config button on a mod
  const filter = h('input', { type: 'text', placeholder: 'Find a file, for example: voicechat', 'aria-label': 'Find a config file', oninput: () => { only = null; draw(); } });
  const list = h('select', { size: 8, 'aria-label': 'Config files', onchange: () => choose(list.value) });
  const editor = h('textarea', { class: 'editor', spellcheck: false, disabled: true, 'aria-label': 'File contents', oninput: () => { save.disabled = editor.value === original; } });
  const save = h('button', { class: 'btn primary', disabled: true, onclick: write }, 'Save file');
  const title = h('span', { class: 'mono dim' }, 'Pick a file to edit.');
  el.append(h('div', { class: 'split' },
    h('div', { class: 'section stack' }, filter, list),
    h('div', { class: 'section stack' }, h('div', { class: 'row between' }, title, save), editor,
      h('p', { class: 'hint' }, 'The old version is kept as a .bak file. Changes apply after a restart. Some mods and plugins rewrite their config when the server stops, so stop it first if a change does not stick.'))));

  function draw() {
    const q = filter.value.toLowerCase();
    clear(list).append(...(only || files).filter((f) => f.toLowerCase().includes(q)).map((f) => h('option', { value: f, selected: f === open }, f)));
  }
  async function choose(file) {
    // the textarea turns CRLF into LF, so compare with what it holds
    if (editor.value !== original && !await confirmBox('Discard changes?', `${open} has unsaved changes.`, 'Discard', true)) { draw(); return; }
    const r = await attempt(() => get(`${url}?file=${encodeURIComponent(file)}`));
    if (!r) return;
    open = file; editor.value = r.text; original = editor.value; editor.disabled = false; save.disabled = true; title.textContent = file;
  }
  async function write() {
    save.disabled = true;
    const r = await attempt(() => post(url, { file: open, text: editor.value }), 'Saved');
    if (!r) { save.disabled = false; return; }
    original = editor.value;
    if (r.restart_needed && await confirmBox('Restart now?', 'The change applies after a restart.', 'Restart')) await attempt(() => post(`/api/servers/${data.name}/restart`));
  }
  attempt(async () => { files = (await get(url)).files; draw(); if (only?.length) choose(only[0]); if (!files.length) title.textContent = 'No config files yet. Start the server once.'; });
}
