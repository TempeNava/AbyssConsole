import { get } from '../api.js';
import { powerServer } from './server.js';
import { h, clear, lamp, bytes, STATE_TEXT } from '../ui.js';

export function mount(el, ctx) {
  const tiles = h('div', { class: 'servers' });
  const system = h('div', { class: 'panel' });
  el.append(h('div', { class: 'head' }, h('h1', null, 'Your servers'), h('a', { class: 'btn primary', href: '#/new', style: 'text-decoration:none' }, 'New server')),
    tiles, h('div', { class: 'section', style: 'margin-top:30px' }, h('h2', null, 'This laptop'), system));

  const bar = (used, total) => h('div', { class: 'bar' }, h('i', { style: `width:${Math.min(100, used / total * 100)}%` }));
  const row = (label, used, total, text) => h('div', { style: 'margin-bottom:14px' }, h('div', { class: 'row', style: 'justify-content:space-between' }, h('span', null, label), h('span', { class: 'dim' }, text)), bar(used, total));

  let timer, alive = true;
  async function draw() {
    const [servers, sys] = await Promise.all([get('/api/servers'), get('/api/system')]).catch(() => [null, null]);
    if (!alive || !servers) return;
    const act = (s, action, label, cls = '') => h('button', { class: `btn small ${cls}`, onclick: async (e) => {
      e.target.disabled = true;
      if (await powerServer(s.name, action)) ctx.jobs.refresh();
      else e.target.disabled = false;
    } }, label);
    clear(tiles).append(...(servers.length ? servers.map((s) => h('div', { class: 'server-tile' },
      h('a', { href: `#/server/${s.name}` }, h('h3', null, lamp(s.state), s.name),
        h('div', { class: 'dim' }, STATE_TEXT[s.state] || s.state, s.memory && `, ${s.memory} RAM`, s.kind && `, ${s.kind.replace('AUTO_', '').toLowerCase()}`),
        h('div', { class: 'mono dim', style: 'margin-top:6px' }, s.address || (s.game ? `port ${s.game}` : ''))),
      h('div', { class: 'row' }, s.state === 'active' || s.state === 'activating' ? [act(s, 'restart', 'Restart'), act(s, 'stop', 'Stop', 'danger')]
        : s.state !== 'deactivating' && act(s, 'start', 'Start', 'primary')))) :
      [h('div', { class: 'welcome' }, h('i', { class: 'mark-big', 'aria-hidden': 'true' }), h('h2', null, 'No servers yet'),
        h('p', { class: 'dim' }, 'Create your first server and invite your friends.'),
        h('a', { class: 'btn primary', href: '#/new/vanilla' }, 'Vanilla server'), h('a', { class: 'btn', href: '#/new/modpack' }, 'Browse modpacks'),
        h('a', { class: 'btn quiet', href: '#/new/paper' }, 'Custom setup'))]));
    const used = sys.mem_total - sys.mem_available;
    clear(system).append(row('Memory', used, sys.mem_total, `${bytes(used)} of ${bytes(sys.mem_total)}`),
      row('Disk', sys.disk_total - sys.disk_free, sys.disk_total, `${bytes(sys.disk_free)} free`),
      h('div', { class: 'dim small' }, `Load ${sys.load.toFixed(2)} on ${sys.cores} cores`),
      sys.temp != null && h('div', { class: 'dim small' }, `Temperature ${sys.temp} °C`),
      sys.battery && h('div', { class: 'small', style: sys.battery.status === 'Discharging' ? 'color:var(--red)' : 'color:var(--dim)' },
        `Battery ${sys.battery.percent}%${sys.battery.status === 'Discharging' ? ', running on battery: check the charger' : `, ${sys.battery.status.toLowerCase()}`}`));
    timer = setTimeout(draw, 5000);
  }
  draw();
  return () => { alive = false; clearTimeout(timer); };
}
