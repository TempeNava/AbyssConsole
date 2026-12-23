import { get, post, upload } from '../api.js';
import { h, clear, bytes, attempt, confirmBox, toast } from '../ui.js';

export function mount(el, data, ctx) {
  const name = data.name, list = h('div'), filter = h('input', { type: 'text', placeholder: 'Filter mods', 'aria-label': 'Filter mods', style: 'max-width:280px', oninput: draw });
  const count = h('span', { class: 'dim' });
  let mods = [], alive = true;
  const picked = h('input', { type: 'file', accept: '.jar', multiple: true, hidden: true, onchange: async () => {
    add.disabled = true;
    for (const file of picked.files) {
      await attempt(async () => {
        await upload(file, 'mod', (part) => { add.textContent = `Uploading ${Math.round(part * 100)}%`; });
        await post(`/api/servers/${name}/mods`, { action: 'add', file: file.name });
      }, `Added ${file.name}. Restart to load it.`);
    }
    picked.value = ''; add.disabled = false; add.textContent = 'Add mod'; load();
  } });
  const add = h('button', { class: 'btn primary', onclick: () => picked.click() }, 'Add mod');
  const openConfig = (files) => { ctx.openConfigs = files; ctx.go(`#/server/${name}/configs`); };
  el.append(h('div', { class: 'row', style: 'margin-bottom:12px' }, filter, count, h('span', { style: 'margin-left:auto' }), add, picked), list,
    h('p', { class: 'hint', style: 'margin-top:12px' }, 'Switching a mod off or on needs a restart. For CurseForge and Modrinth servers the pack may bring removed mods back when it updates.'));

  function draw() {
    const q = filter.value.toLowerCase(), shown = mods.filter((m) => m.name.toLowerCase().includes(q));
    count.textContent = `${shown.length} of ${mods.length} mods, ${mods.filter((m) => !m.enabled).length} switched off`;
    clear(list).append(shown.length ? h('table', null, h('tbody', null, shown.map((m) => h('tr', null,
      h('td', null, h('label', { class: 'check', style: 'align-items:center' }, h('input', { type: 'checkbox', checked: m.enabled, 'aria-label': `${m.name} enabled`, onchange: async (e) => {
        e.target.disabled = true; await attempt(() => post(`/api/servers/${name}/mods`, { action: 'toggle', file: m.file })); load(); } }), h('span', { class: m.enabled ? '' : 'dim' }, m.name))),
      h('td', { class: 'num dim' }, bytes(m.size)),
      h('td', { class: 'num' }, m.configs.length > 0 && h('button', { class: 'btn small', style: 'margin-right:8px', onclick: () => openConfig(m.configs) }, 'Config'), h('button', { class: 'btn small danger', onclick: async () => { if (await confirmBox('Delete this mod?', `${m.name} is removed from the server.`, 'Delete', true)) { await attempt(() => post(`/api/servers/${name}/mods`, { action: 'delete', file: m.file })); load(); } } }, 'Delete')))))
    ) : h('div', { class: 'empty' }, mods.length ? 'No mod matches.' : 'No mods found in this server.'));
  }
  async function load() { try { mods = await get(`/api/servers/${name}/mods`); } catch { return; } if (alive) draw(); }
  load();
  return { dispose: () => { alive = false; } };
}
