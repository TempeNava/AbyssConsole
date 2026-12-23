import { get, post } from '../api.js';
import { h, clear, bytes, attempt, confirmBox } from '../ui.js';

export function mount(el, data) {
  const name = data.name, list = h('div'), filter = h('input', { type: 'text', placeholder: 'Filter mods', 'aria-label': 'Filter mods', style: 'max-width:280px', oninput: draw });
  const count = h('span', { class: 'dim' });
  let mods = [], alive = true;
  el.append(h('div', { class: 'row', style: 'margin-bottom:12px' }, filter, count), list,
    h('p', { class: 'hint', style: 'margin-top:12px' }, 'Switching a mod off or on needs a restart. For CurseForge and Modrinth servers the pack may bring removed mods back when it updates.'));

  function draw() {
    const q = filter.value.toLowerCase(), shown = mods.filter((m) => m.name.toLowerCase().includes(q));
    count.textContent = `${shown.length} of ${mods.length} mods, ${mods.filter((m) => !m.enabled).length} switched off`;
    clear(list).append(shown.length ? h('table', null, h('tbody', null, shown.map((m) => h('tr', null,
      h('td', null, h('label', { class: 'check', style: 'align-items:center' }, h('input', { type: 'checkbox', checked: m.enabled, 'aria-label': `${m.name} enabled`, onchange: async (e) => {
        e.target.disabled = true; await attempt(() => post(`/api/servers/${name}/mods`, { action: 'toggle', file: m.file })); load(); } }), h('span', { class: m.enabled ? '' : 'dim' }, m.name))),
      h('td', { class: 'num dim' }, bytes(m.size)),
      h('td', { class: 'num' }, h('button', { class: 'btn small danger', onclick: async () => { if (await confirmBox('Delete this mod?', `${m.name} is removed from the server.`, 'Delete', true)) { await attempt(() => post(`/api/servers/${name}/mods`, { action: 'delete', file: m.file })); load(); } } }, 'Delete')))))
    ) : h('div', { class: 'empty' }, mods.length ? 'No mod matches.' : 'No mods found in this server.'));
  }
  async function load() { try { mods = await get(`/api/servers/${name}/mods`); } catch { return; } if (alive) draw(); }
  load();
  return { dispose: () => { alive = false; } };
}
