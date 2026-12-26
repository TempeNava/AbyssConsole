import { get, post } from '../api.js';
import { h, clear, bytes, duration, copyText, selecting, attempt, confirmBox, when, loaderName, STATE_TEXT } from '../ui.js';

export function mount(el, data) {
  const root = h('div');
  el.append(root);
  const ledger = (rows) => h('div', { class: 'ledger' }, rows.filter(Boolean).map(([k, v]) => h('div', null, h('span', null, k), h('span', null, v))));

  const crash = h('div', { class: 'panel bad', style: 'margin-bottom:24px' });
  let asked = null; // the crash that is shown
  async function explain(name) {
    clear(crash).append(h('h3', null, 'The server crashed'), h('p', { class: 'dim' }, 'Reading the log...'));
    const r = await get(`/api/servers/${name}/why`).catch(() => null);
    clear(crash).append(h('h3', null, asked > 0 ? `The server crashed, ${when(asked)}` : 'The server crashed'),
      h('p', null, r ? r.hint : 'Could not read the log. Check the Console tab.'),
      r?.lines.length > 0 && h('pre', { class: 'console', style: 'height:auto;max-height:260px' }, r.lines.join('\n')));
  }

  const minutes = (s) => `${Math.max(1, Math.round(s / 60))} min`;
  function progress({ elapsed, usual }) {
    const parts = ['Starting.', elapsed != null && `Running for ${minutes(elapsed)}.`];
    if (usual) parts.push(`Last start took about ${minutes(usual)}`, elapsed == null ? '.' : usual - elapsed > 30 ? `, so about ${minutes(usual - elapsed)} left.` : ', so it should be ready any moment.');
    else parts.push('No earlier start to estimate from. Big modpacks take 5 minutes or more.');
    return parts.filter(Boolean).join(' ').replace(/ ([.,])/g, '$1');
  }

  function draw(d) {
    if (selecting(root)) return;
    const crashed = d.state === 'failed' || (d.crashed_at && d.state !== 'active');
    if (!crashed) { asked = null; clear(crash); }
    else if (asked !== (d.crashed_at || 0)) { asked = d.crashed_at || 0; explain(d.name); }
    const up = d.state === 'active';
    const players = d.online ? `${d.online.count} of ${d.online.max}${d.online.names.length ? ': ' + d.online.names.join(', ') : ''}` : '-';
    const disk = d.disk || {};
    clear(root).append(
      d.address
        ? h('div', { class: 'plate' }, h('span', { class: 'label' }, 'Join with'), h('code', null, d.address), h('button', { class: 'btn', onclick: () => copyText(d.address) }, 'Copy'))
        : h('div', { class: 'panel warn', style: 'margin-bottom:24px' }, 'No join address yet. Tailscale has no IP on this laptop, or the server has no game port.'),
      d.note && h('div', { class: 'panel', style: 'margin-bottom:24px' }, h('p', { style: 'white-space:pre-wrap' }, d.note),
        h('button', { class: 'btn', onclick: () => copyText([d.address && `Server: ${d.address}`, d.note, d.map && `Map: ${d.map}`].filter(Boolean).join('\n')) }, 'Copy for friends')),
      d.busy && h('div', { class: 'panel warn', style: 'margin-bottom:24px' }, 'A task is running on this server. See the task list in the corner.'),
      crashed && crash,
      d.starting && h('div', { class: 'panel warn', style: 'margin-bottom:24px' }, progress(d.starting)),
      d.state === 'deactivating' && h('div', { class: 'panel warn', style: 'margin-bottom:24px' }, 'Stopping, not frozen: players get a 30 second warning, then the world is saved. Big modpacks can take a few minutes. Use Force close only if nothing changes for 5 minutes.'),
      h('div', { class: 'grid2', style: 'gap:36px' },
        h('div', { class: 'section' }, h('h2', null, 'Right now'), ledger([
          ['Status', STATE_TEXT[d.state] || d.state], up && ['Players', players], up && d.tps != null && ['Speed', `${d.tps} ticks per second (${d.mspt} ms per tick)`],
          up && d.usage?.memory && ['Memory used', d.usage.memory], up && ['Running for', duration(d.uptime)]])),
        h('div', { class: 'section' }, h('h2', null, 'Details'), ledger([
          ['Game', [loaderName(d.kind), d.version].filter(Boolean).join(' ') || '-'], ['Memory limit', d.memory || '-'], ['Game port', d.game], d.map && ['Live map', h('a', { href: d.map, target: '_blank', rel: 'noopener' }, d.map)],
          disk.world != null && ['World size', bytes(disk.world)], disk.backups != null && ['Backups', bytes(disk.backups)], disk.total != null && ['Whole server folder', bytes(disk.total)]]))));
  }
  draw(data);
  return { update: draw };
}
