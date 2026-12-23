import { h, clear, bytes, duration, copyText, STATE_TEXT } from '../ui.js';

export function mount(el, data) {
  const root = h('div');
  el.append(root);
  const ledger = (rows) => h('div', { class: 'ledger' }, rows.filter(Boolean).map(([k, v]) => h('div', null, h('span', null, k), h('span', null, v))));

  function draw(d) {
    const up = d.state === 'active';
    const players = d.online ? `${d.online.count} of ${d.online.max}${d.online.names.length ? ': ' + d.online.names.join(', ') : ''}` : '-';
    const disk = d.disk || {};
    clear(root).append(
      d.address
        ? h('div', { class: 'plate' }, h('span', { class: 'label' }, 'Join with'), h('code', null, d.address), h('button', { class: 'btn', onclick: () => copyText(d.address) }, 'Copy'))
        : h('div', { class: 'panel warn', style: 'margin-bottom:24px' }, 'No join address yet. Tailscale has no IP on this laptop, or the server has no game port.'),
      d.busy && h('div', { class: 'panel warn', style: 'margin-bottom:24px' }, 'A task is running on this server. See the task list in the corner.'),
      d.state === 'failed' && h('div', { class: 'panel bad', style: 'margin-bottom:24px' }, 'The server crashed and gave up restarting. Check the log in the Console tab, then press Start again.'),
      h('div', { class: 'grid2', style: 'gap:36px' },
        h('div', { class: 'section' }, h('h2', null, 'Right now'), ledger([
          ['Status', STATE_TEXT[d.state] || d.state], up && ['Players', players], up && d.tps != null && ['Speed', `${d.tps} ticks per second (${d.mspt} ms per tick)`],
          up && d.usage?.memory && ['Memory used', `${d.usage.memory}, CPU ${d.usage.cpu}`], up && ['Running for', duration(d.uptime)]])),
        h('div', { class: 'section' }, h('h2', null, 'Details'), ledger([
          ['Game', d.kind || '-'], ['Memory limit', d.memory || '-'], ['Game port', d.game], d.map && ['Live map', h('a', { href: d.map, target: '_blank', rel: 'noopener' }, d.map)],
          disk.world != null && ['World size', bytes(disk.world)], disk.backups != null && ['Backups', bytes(disk.backups)], disk.total != null && ['Whole server folder', bytes(disk.total)]]))));
  }
  draw(data);
  return { update: draw };
}
