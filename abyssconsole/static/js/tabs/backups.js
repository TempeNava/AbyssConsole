import { get, post } from '../api.js';
import { h, clear, bytes, when, attempt, confirmBox, isoDates } from '../ui.js';

export function mount(el, data, ctx) {
  const name = data.name, list = h('div'), info = h('p', { class: 'dim' });
  const make = h('button', { class: 'btn primary', onclick: async () => { if (await attempt(() => post(`/api/servers/${name}/backup`), 'Backup started. It runs in the background.')) ctx.jobs.refresh(); } }, 'Back up now');
  const auto = h('div', { class: 'section stack' });
  el.append(h('div', { class: 'section row' }, h('div', { class: 'grow' }, h('h2', null, 'Create backup'), h('div', { class: 'dim' }, 'Works while the server runs.'), info), make),
    auto, h('div', { class: 'section' }, h('h2', null, 'Backup history'), list));
  let alive = true;

  async function loadAuto() {
    let a;
    try { a = (await get(`/api/servers/${name}/tasks`)).auto; } catch { return; }
    if (!alive) return;
    const on = h('input', { type: 'checkbox', checked: a.enabled });
    const hours = h('select', null, [...new Set([1, 2, 3, 6, 12, 24, 48, a.hours])].sort((x, y) => x - y).map((n) => h('option', { value: n, selected: n === a.hours }, `Every ${n} ${n === 1 ? 'hour' : 'hours'}`)));
    const keep = h('input', { type: 'number', min: 1, max: 50, value: a.keep });
    const save = async () => { if (await attempt(() => post(`/api/servers/${name}/autobackup`, { enabled: on.checked, hours: hours.value, keep: keep.value }), 'Saved')) loadAuto(); };
    clear(auto).append(h('h2', null, 'Automatic backups'), h('label', { class: 'check' }, on, h('span', null, 'Back up while the server runs')),
      h('div', { class: 'grid2' }, h('label', { class: 'field' }, h('span', null, 'How often'), hours), h('label', { class: 'field' }, h('span', null, 'How many to keep'), keep)),
      a.enabled && h('p', { class: 'dim small' }, `Next one ${when(Math.max(a.last, a.since) + a.hours * 3600)}, if the server is running then.`),
      h('p', { class: 'hint' }, 'Only the oldest automatic backups are removed. Manual ones are never deleted. The nightly backup with restart is under Settings.'),
      h('div', { class: 'row end' }, h('button', { class: 'btn', onclick: save }, 'Save')));
  }
  loadAuto();

  async function load() {
    let d;
    try { d = await get(`/api/servers/${name}/backups`); } catch { return; }
    if (!alive) return;
    info.textContent = `${bytes(d.free)} free on the disk. `;
    clear(list).append(d.items.length ? h('table', null, h('thead', null, h('tr', null, h('th', null, 'Backup'), h('th', null, 'Made'), h('th', { class: 'num' }, 'Size'), h('th'))),
      h('tbody', null, d.items.map((b) => h('tr', null, h('td', { class: 'mono' }, isoDates(b.name)), h('td', null, when(b.time)), h('td', { class: 'num' }, bytes(b.size)),
        h('td', { class: 'num' }, h('div', { class: 'row end' },
          h('a', { class: 'btn small', href: `/api/servers/${name}/backup-file?file=${encodeURIComponent(b.name)}`, style: 'text-decoration:none' }, 'Download'),
          h('button', { class: 'btn small', onclick: async () => {
            if (await confirmBox('Restore this backup?', `${name} stops, its current world is kept aside, and ${b.name} takes its place. The server starts again afterwards if it was running.`, 'Restore', true)) {
              if (await attempt(() => post(`/api/servers/${name}/restore`, { file: b.name }), 'Restore started')) ctx.jobs.refresh();
            } } }, 'Restore'),
          h('button', { class: 'btn small danger', onclick: async () => { if (await confirmBox('Delete this backup?', b.name, 'Delete', true)) { await attempt(() => post(`/api/servers/${name}/rmbackup`, { file: b.name }), 'Backup deleted'); load(); } } }, 'Delete'))))))
    ) : h('div', { class: 'empty' }, 'No backups yet.'));
  }
  const onDone = () => load();
  window.addEventListener('jobs-finished', onDone);
  load();
  return { dispose: () => { alive = false; window.removeEventListener('jobs-finished', onDone); } };
}
