import { get, post } from '../api.js';
import { powerServer } from './server.js';
import { h, clear, bytes, copyText, loaderName, serverBadge, moreButton, attempt, confirmBox, toast, STATE_TEXT } from '../ui.js';

export function mount(el, ctx) {
  const tiles = h('div', { class: 'servers' });
  const system = h('div', { class: 'panel' });
  el.append(h('div', { class: 'head' }, h('h1', null, 'Your servers'), h('a', { class: 'btn primary', href: '#/new', style: 'text-decoration:none' }, 'New server')),
    tiles, h('div', { class: 'section', style: 'margin-top:30px' }, h('h2', null, 'This laptop'), system));

  const bar = (used, total) => h('div', { class: 'bar' }, h('i', { style: `width:${Math.min(100, used / total * 100)}%` }));
  const row = (label, used, total, text) => h('div', { style: 'margin-bottom:14px' }, h('div', { class: 'row', style: 'justify-content:space-between' }, h('span', null, label), h('span', { class: 'dim' }, text)), bar(used, total));

  let timer, alive = true;
  // pinned servers come first; remembered in this browser
  let pins = [];
  try { pins = JSON.parse(localStorage.getItem('pins')).filter((p) => typeof p === 'string'); } catch { /* none yet */ }
  const pin = (name) => {
    if (pins.includes(name)) pins = pins.filter((p) => p !== name);
    else if (pins.length < 4) pins = [...pins, name];
    else return toast('You can pin 4 servers. Unpin one first.', 'error');
    try { localStorage.setItem('pins', JSON.stringify(pins)); } catch { /* private window */ }
    clearTimeout(timer); draw();
  };
  const kill = async (name) => {
    if (!await confirmBox(`Force close ${name}?`, 'The server is killed without saving. Changes since the last autosave are lost.', 'Force close', true)) return;
    await attempt(() => post(`/api/servers/${name}/kill`), 'Server closed');
  };
  async function draw() {
    const [servers, sys] = await Promise.all([get('/api/servers'), get('/api/system')]).catch(() => [null, null]);
    if (!alive || !servers) return;
    const online = Object.fromEntries(await Promise.all(servers.filter((s) => s.state === 'active').map(async (s) => [s.name, (await get(`/api/servers/${s.name}`).catch(() => null))?.online])));
    if (!alive) return;
    if (tiles.contains(document.activeElement)) { timer = setTimeout(draw, 5000); return; } // keep the keyboard focus
    const act = (s, action, label, cls = '') => h('button', { class: `btn ${cls}`, onclick: async (e) => {
      e.target.disabled = true; e.target.blur();
      if (await powerServer(s.name, action)) ctx.jobs.refresh();
      else e.target.disabled = false;
    } }, label);
    pins = pins.filter((p) => servers.some((s) => s.name === p)); // a deleted server frees its pin
    servers.sort((a, b) => pins.includes(b.name) - pins.includes(a.name));
    const card = (s) => {
      const up = s.state === 'active' || s.state === 'activating', players = online[s.name];
      return h('div', { class: 'server-tile' },
        h('div', { class: 'top-line' }, serverBadge(s, () => { document.activeElement?.blur(); clearTimeout(timer); draw(); }),
          h('h3', { class: 'grow' }, h('a', { href: `#/server/${s.name}` }, s.name)),
          h('button', { class: 'btn small quiet', type: 'button', 'aria-pressed': String(pins.includes(s.name)), title: 'Pinned servers are listed first (max 4)', onclick: (e) => { e.target.blur(); pin(s.name); } }, pins.includes(s.name) ? 'Pinned' : 'Pin'),
          h('span', { class: `pill ${s.state}` }, STATE_TEXT[s.state] || s.state)),
        h('div', { class: 'players' }, players ? [h('b', null, `${players.count}/${players.max}`), ' players'] : h('span', { class: 'dim' }, s.memory ? `${s.memory} RAM` : '')),
        h('div', { class: 'row' }, h('span', { class: 'grow dim' }, [loaderName(s.kind), s.version].filter(Boolean).join(' · ')),
          s.address && h('button', { class: 'btn primary', title: `Copy ${s.address}`, onclick: (e) => { e.target.blur(); copyText(s.address); } }, 'Join'),
          up ? [act(s, 'stop', 'Stop', 'danger'), moreButton('More actions', [['Restart', () => powerServer(s.name, 'restart')], ['Force close (kill)', () => kill(s.name), 'danger']])]
            : s.state !== 'deactivating' && act(s, 'start', 'Start', 'start')),
        h('div', { class: 'where small' }, h('div', null, 'Path: ', h('a', { class: 'mono', href: `#/files/${encodeURIComponent(s.name)}`, title: 'Open in Server files' }, s.path)),
          h('div', null, 'Java: ', h('span', { class: 'mono' }, s.address || (s.game ? `port ${s.game}` : '-')))));
    };
    clear(tiles).append(...(servers.length ? servers.map(card) :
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
