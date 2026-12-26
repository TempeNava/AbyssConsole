import { get, post, upload } from '../api.js';
import { h, clear, bytes, attempt, confirmBox, segmented, icon } from '../ui.js';

export function mount(el, data, ctx) {
  const name = data.name, one = data.plugins ? 'plugin' : 'mod', many = `${one}s`, list = h('div'), filter = h('input', { type: 'text', placeholder: `Filter ${many}`, 'aria-label': `Filter ${many}`, style: 'max-width:280px', oninput: draw });
  const count = h('span', { class: 'dim' });
  let mods = [], alive = true, show = 'all', logos = {};
  get(`/api/servers/${name}/modicons`).then((found) => { logos = found; if (alive && mods.length) draw(); }).catch(() => {});
  const which = segmented(`Show ${many}`, [['all', 'All'], ['on', 'On'], ['off', 'Off']], show, (v) => { show = v; draw(); });
  const picked = h('input', { type: 'file', accept: '.jar', multiple: true, hidden: true, onchange: async () => {
    add.disabled = true;
    for (const file of picked.files) {
      await attempt(async () => {
        await upload(file, 'mod', (part) => { add.textContent = `Uploading ${Math.round(part * 100)}%`; });
        await post(`/api/servers/${name}/mods`, { action: 'add', file: file.name });
      }, `Added ${file.name}. Restart to load it.`);
    }
    picked.value = ''; add.disabled = false; add.textContent = `Add ${one}`; load();
  } });
  const add = h('button', { class: 'btn primary', onclick: () => picked.click() }, `Add ${one}`);
  const openConfig = (files) => { ctx.openConfigs = files; ctx.go(`#/server/${name}/configs`); };
  el.append(h('div', { class: 'row', style: 'margin-bottom:12px' }, filter, which, count, h('span', { style: 'margin-left:auto' }), add, picked), list,
    h('p', { class: 'hint', style: 'margin-top:12px' }, `Switching a ${one} off or on needs a restart.`, data.plugins ? '' : ' For CurseForge and Modrinth servers the pack may bring removed mods back when it updates.'));

  function draw() {
    const q = filter.value.toLowerCase(), shown = mods.filter((m) => m.name.toLowerCase().includes(q) && (show === 'all' || m.enabled === (show === 'on')));
    count.textContent = `${shown.length} of ${mods.length} ${many}, ${mods.filter((m) => !m.enabled).length} switched off`;
    clear(list).append(shown.length ? h('div', { class: 'modgrid' }, shown.map((m) => h('div', { class: `section mod${m.enabled ? '' : ' off'}` },
      h('div', { class: 'icon-box' }, logos[m.file] ? h('img', { src: logos[m.file], alt: '' }) : icon('mods')),
      h('div', { class: 'grow' }, h('b', null, m.name), m.file !== m.name && h('div', { class: 'dim small mono' }, m.file), h('div', { class: 'dim small' }, bytes(m.size))),
      h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: m.enabled, 'aria-label': `${m.name} enabled`, onchange: async (e) => {
        e.target.disabled = true; await attempt(() => post(`/api/servers/${name}/mods`, { action: 'toggle', file: m.file })); load(); } })),
      h('div', { class: 'row end acts' }, m.configs.length > 0 && h('button', { class: 'btn small', onclick: () => openConfig(m.configs) }, 'Config'),
        h('button', { class: 'btn small danger', onclick: async () => { if (await confirmBox(`Delete this ${one}?`, `${m.name} is removed from the server.`, 'Delete', true)) { await attempt(() => post(`/api/servers/${name}/mods`, { action: 'delete', file: m.file })); load(); } } }, 'Delete'))))
    ) : h('div', { class: 'empty' }, mods.length ? `No ${one} matches.` : `No ${many} found in this server.`));
  }
  async function load() { try { mods = await get(`/api/servers/${name}/mods`); } catch { return; } if (alive) draw(); }
  load();
  return { dispose: () => { alive = false; } };
}
