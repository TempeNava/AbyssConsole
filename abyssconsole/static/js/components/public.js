// What visitors see above the login form: only what the owner ticked in Settings.
import { get, post } from '../api.js';
import { h, clear, lamp, hm, attempt, copyText, selecting, STATE_TEXT } from '../ui.js';

export function mountPublic(box, onFirst) {
  let first = true;
  const card = (s) => h('div', { class: 'panel' },
    h('div', { class: 'row' }, s.state && lamp(s.state), h('h3', null, s.name), s.state && h('span', { class: 'dim' }, STATE_TEXT[s.state] || s.state)),
    s.address && h('div', { class: 'row', style: 'margin-top:8px' }, h('code', null, s.address), h('button', { class: 'btn', onclick: () => copyText(s.address) }, 'Copy')),
    s.note && h('p', { style: 'margin-top:8px;white-space:pre-wrap' }, s.note),
    s.players && h('p', { style: 'margin-top:8px' }, s.players.length ? `Online: ${s.players.join(', ')}` : 'Nobody is online.'),
    s.map && h('p', { style: 'margin-top:8px' }, h('a', { href: s.map, target: '_blank', rel: 'noopener' }, 'Open the live map')),
    s.playtime?.length > 0 && h('div', { class: 'ledger', style: 'margin-top:10px' }, s.playtime.map(([name, secs]) => h('div', null, h('span', null, name), h('span', null, hm(secs))))),
    s.can_start && h('button', { class: 'btn primary', style: 'margin-top:10px', onclick: async (e) => {
      e.target.disabled = true;
      await attempt(() => post('/api/public/start', { name: s.name }), 'Starting. This takes a few minutes.');
      setTimeout(load, 6000);
    } }, 'Start the server'));
  async function load() {
    const list = await get('/api/public').catch(() => null);
    if (list && !selecting(box)) clear(box).append(...list.map(card));
    if (first) { first = false; onFirst(list?.length > 0); }
  }
  const poll = async () => { await load(); setTimeout(() => box.isConnected && poll(), 10000); };
  poll();
}
