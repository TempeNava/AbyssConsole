import { get, post } from '../api.js';
import { h, clear, attempt, promptBox, confirmBox, segmented } from '../ui.js';

export function mount(el, data) {
  const name = data.name, root = h('div'); el.append(root);
  let timer, alive = true, only = 'all';
  const search = h('input', { type: 'text', placeholder: 'Search players', 'aria-label': 'Search players', oninput: () => narrow() });
  const narrow = () => {
    const q = search.value.toLowerCase();
    for (const card of root.children) card.hidden = only !== 'all' && card.dataset.kind !== only;
    for (const one of root.querySelectorAll('[data-player]')) one.hidden = !one.dataset.player.includes(q);
  };
  el.prepend(h('div', { class: 'row between', style: 'margin-bottom:14px' }, search,
    segmented('Show', [['all', 'All'], ['online', 'Online'], ['white', 'Whitelist'], ['ops', 'Operators'], ['banned', 'Banned']], only, (v) => { only = v; narrow(); }),
    h('button', { class: 'btn', onclick: () => load() }, 'Refresh')));
  const act = (action, player, reason, success) => attempt(async () => { await post(`/api/servers/${name}/players`, { action, name: player, reason }); await load(); }, success);

  function adder(placeholder, action, label) {
    const input = h('input', { type: 'text', placeholder, maxLength: 16, style: 'max-width:200px', 'aria-label': placeholder, autocomplete: 'off' });
    const add = () => { if (input.value.trim()) act(action, input.value.trim(), '', null).then(() => { input.value = ''; }); };
    input.addEventListener('keydown', (e) => e.key === 'Enter' && add());
    return h('div', { class: 'row', style: 'margin-top:10px' }, input, h('button', { class: 'btn', onclick: add }, label));
  }
  const chips = (names, removeAction) => h('div', { class: 'chips' }, names.length ? names.map((n) => h('span', { class: 'chip', 'data-player': n.toLowerCase() }, n,
    h('button', { 'aria-label': `Remove ${n}`, title: 'Remove', onclick: () => act(removeAction, n, '', `${n} removed`) }, '×'))) : h('span', { class: 'dim' }, 'Nobody'));

  async function load() {
    clearTimeout(timer);
    let d;
    try { d = await get(`/api/servers/${name}/players`); } catch { return; }
    if (!alive) return;
    const typing = root.contains(document.activeElement) && ['INPUT', 'SELECT'].includes(document.activeElement.tagName);
    if (!typing) clear(root).append(
      h('div', { class: 'section', 'data-kind': 'online' }, h('h2', null, 'Online now'),
        !d.running ? h('p', { class: 'dim' }, 'Start the server to see who is online.') :
          d.online?.names.length ? h('table', null, h('tbody', null, d.online.names.map((n) => h('tr', { 'data-player': n.toLowerCase() }, h('td', null, n),
            h('td', { class: 'num' }, h('div', { class: 'row end' },
              h('select', { 'aria-label': `Game mode of ${n}`, style: 'width:auto', onchange: (e) => { const mode = e.target.value; e.target.value = ''; e.target.blur(); if (mode) act(mode, n, '', `${n} is now in ${mode}`); } },
                h('option', { value: '' }, 'Game mode'), ['survival', 'creative', 'spectator'].map((m) => h('option', { value: m }, m))),
              h('button', { class: 'btn small', onclick: () => act('heal', n, '', `${n} healed`) }, 'Heal'),
              h('button', { class: 'btn small', onclick: () => act('feed', n, '', `${n} fed`) }, 'Feed'),
              h('button', { class: 'btn small', onclick: async () => { const r = await promptBox(`Message ${n}`, 'Only they see it', '', 'Send'); if (r?.trim()) act('message', n, r, 'Sent'); } }, 'Message'),
              h('button', { class: 'btn small', onclick: async () => { const r = await promptBox(`Kick ${n}`, 'Reason (optional)', '', 'Kick'); if (r !== null) act('kick', n, r, `${n} kicked`); } }, 'Kick'),
              h('button', { class: 'btn small danger', onclick: async () => { if (await confirmBox(`Ban ${n}?`, 'They cannot join until you unban them below.', 'Ban', true)) act('ban', n, '', `${n} banned`); } }, 'Ban')))))))
            : h('p', { class: 'dim' }, 'Nobody is online.')),
      h('div', { class: 'section', 'data-kind': 'white' }, h('h2', null, 'Whitelist'), chips(d.whitelist, 'whitelist_remove'), adder('Player name', 'whitelist_add', 'Add to whitelist'),
        !d.running && h('p', { class: 'hint', style: 'margin-top:8px' }, 'Changes need the server to be running.')),
      h('div', { class: 'section', 'data-kind': 'ops' }, h('h2', null, 'Operators'), chips(d.ops, 'deop'), adder('Player name', 'op', 'Make operator')),
      h('div', { class: 'section', 'data-kind': 'banned' }, h('h2', null, 'Banned'), chips(d.banned, 'pardon')));
    narrow();
    timer = setTimeout(load, 6000);
  }
  load();
  return { dispose: () => { alive = false; clearTimeout(timer); } };
}
