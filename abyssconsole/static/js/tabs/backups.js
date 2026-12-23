import { get, post } from '../api.js';
import { h, clear, bytes, when, attempt, confirmBox, toast } from '../ui.js';

export function mount(el, data, ctx) {
  const name = data.name, list = h('div'), info = h('p', { class: 'dim' });
  const make = h('button', { class: 'btn primary', onclick: async () => { if (await attempt(() => post(`/api/servers/${name}/backup`), 'Backup started. It runs in the background.')) ctx.jobs.refresh(); } }, 'Back up now');
  el.append(h('div', { class: 'row', style: 'margin-bottom:12px' }, make, info), list);
  let alive = true;

  async function load() {
    let d;
    try { d = await get(`/api/servers/${name}/backups`); } catch { return; }
    if (!alive) return;
    info.textContent = `${bytes(d.free)} free on the disk. Manual backups stay until you delete them. Nightly ones are cleaned up by the schedule.`;
    clear(list).append(d.items.length ? h('table', null, h('thead', null, h('tr', null, h('th', null, 'Backup'), h('th', null, 'Made'), h('th', { class: 'num' }, 'Size'), h('th'))),
      h('tbody', null, d.items.map((b) => h('tr', null, h('td', { class: 'mono' }, b.name), h('td', null, when(b.time)), h('td', { class: 'num' }, bytes(b.size)),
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
