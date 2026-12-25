// What players carry: inventory, ender chest, mod slots and backpacks. Click a slot to change it.
import { get, post } from '../api.js';
import { h, clear, attempt, confirmBox, when } from '../ui.js';

const modOf = (id) => id.split(':')[0];
const pretty = (id) => id.split(':')[1].split('/').pop().replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());

const image = (src) => new Promise((done, fail) => { const i = new Image(); i.onload = () => done(i); i.onerror = fail; i.src = src; });

// A block item seen from above at an angle, like in the game. Animated textures are tall: only the first square is used.
function cube(icon) {
  const canvas = h('canvas', { width: 64, height: 64 }), c = canvas.getContext('2d');
  Promise.all([icon.top, icon.left, icon.right].map(image)).then((faces) => {
    [[28, 14, -28, 14, 32, 2, 0], [28, 14, 0, 30, 4, 16, 0.2], [28, -14, 0, 30, 32, 30, 0.4]].forEach(([a, b, cc, d, e, f, shade], i) => {
      const n = faces[i].naturalWidth;
      c.setTransform(a / n, b / n, cc / n, d / n, e, f);
      c.imageSmoothingEnabled = false;
      c.drawImage(faces[i], 0, 0, n, n, 0, 0, n, n);
      c.fillStyle = `rgba(0,0,0,${shade})`;
      c.fillRect(0, 0, n, n);
    });
  }).catch(() => {});
  return canvas;
}

export function mount(el, data) {
  const url = `/api/servers/${data.name}`;
  const people = h('div', { class: 'row', style: 'margin-bottom:16px' }), tools = h('div', { class: 'stack' }), body = h('div');
  const search = h('input', { type: 'text', placeholder: 'Find an item', 'aria-label': 'Find an item', style: 'max-width:280px', oninput: draw });
  const hidden = new Set(); // mods switched off in the filter
  let uuid = null, sections = [], picked = null, icons = {}, problem = null;
  el.append(people, tools, body,
    h('p', { class: 'hint', style: 'margin-top:20px' }, 'The player must be offline, and backpacks of some mods need the server stopped. The file from before your last change is kept next to it, ending in .before-panel.'));

  const key = (item) => `${item.file}/${item.path.join('/')}`;
  const change = async (body_, done) => {
    if (await attempt(() => post(`${url}/inventory`, { uuid, ...body_ }), done)) { picked = null; await load(); }
  };

  function slot(item) {
    if (!item) return h('button', { class: 'slot', disabled: true, 'aria-label': 'Empty slot' });
    const match = !hidden.has(modOf(item.id)) && item.id.replaceAll('_', ' ').includes(search.value.toLowerCase());
    const icon = icons[item.id], label = `${pretty(item.id)}${item.count > 1 ? `, ${item.count}` : ''} (${item.id})`;
    return h('button', { class: `slot full${match ? '' : ' off'}`, title: label, 'aria-label': label, 'data-id': item.id, 'aria-pressed': String(picked === key(item)),
      onclick: () => { picked = picked === key(item) ? null : key(item); draw(); } },
    !icon ? h('em', null, pretty(item.id)) : icon.flat ? h('img', { src: icon.flat, alt: '' }) : cube(icon),
    item.count > 1 && h('b', null, item.count), item.inside.length > 0 && h('i', { title: 'Holds items' }, '▣'));
  }

  function details(item) {
    const count = h('input', { type: 'number', min: 1, max: 64, value: item.count, style: 'width:90px', 'aria-label': 'Count' });
    const target = { file: item.file, path: item.path, id: item.id };
    return h('div', { class: 'panel stack', style: 'margin:12px 0;max-width:720px' },
      h('div', null, h('h3', null, pretty(item.id)), h('div', { class: 'mono dim' }, item.id)),
      h('div', { class: 'row' }, count, h('button', { class: 'btn primary', onclick: () => change({ action: 'set', ...target, count: +count.value }, 'Count changed') }, 'Set count'),
        h('button', { class: 'btn danger', onclick: async () => {
          if (await confirmBox(`Remove ${pretty(item.id)}?`, item.inside.length ? 'Everything inside it goes too.' : 'It disappears from the player.', 'Remove', true)) change({ action: 'remove', ...target }, 'Removed');
        } }, 'Remove')),
      item.inside.map(section));
  }

  function adder(sec) {
    const id = h('input', { type: 'text', placeholder: 'minecraft:bread', 'aria-label': 'Item id', style: 'max-width:240px' });
    const count = h('input', { type: 'number', min: 1, max: 64, value: 1, 'aria-label': 'Count', style: 'width:80px' });
    return h('div', { class: 'row', style: 'margin-top:8px' }, id, count,
      h('button', { class: 'btn', onclick: () => change({ action: 'add', file: sec.file, path: sec.path, id: id.value, count: +count.value }, 'Added') }, 'Add item'));
  }

  function section(sec) {
    const at = new Map(sec.items.map((i) => [i.slot, i]));
    const grid = (slots, cls = '') => h('div', { class: `slots ${cls}` }, slots.map(slot));
    const range = (from, n) => Array.from({ length: n }, (_, i) => at.get(from + i));
    let grids;
    if (sec.kind === 'Inventory') {
      // helmet, chest, legs, boots, a gap, then the off hand
      grids = [h('div', { class: 'slots mc-top' }, [103, 102, 101, 100].map((n) => slot(at.get(n))), h('span'), slot(at.get(-106))),
        grid(range(9, 27)), grid(range(0, 9), 'hotbar')];
    } else if (sec.kind === 'EnderItems') grids = [grid(range(0, 27))];
    else grids = [grid([...sec.items].sort((a, b) => (a.slot ?? 0) - (b.slot ?? 0)))];
    const open = sec.items.find((i) => key(i) === picked);
    // a selected item may sit deeper, inside one of this section's items
    const holds = (i) => key(i) === picked || i.inside.some((s) => s.items.some(holds));
    const via = open || sec.items.find(holds);
    return h('div', { class: 'section' }, h('h2', null, sec.title), h('div', { class: 'mc' }, grids),
      (sec.kind === 'Inventory' || sec.kind === 'EnderItems') && adder(sec), via && details(via));
  }

  function draw() {
    const mods = new Set();
    const collect = (list) => list.forEach((s) => s.items.forEach((i) => { mods.add(modOf(i.id)); collect(i.inside); }));
    collect(sections);
    clear(tools).append(...(uuid ? [search, h('div', { class: 'chips', style: 'margin-bottom:18px', role: 'group', 'aria-label': 'Show items from' },
      [...mods].sort().map((m) => h('button', { class: 'btn small', 'aria-pressed': String(!hidden.has(m)),
        onclick: () => { hidden.has(m) ? hidden.delete(m) : hidden.add(m); draw(); } }, m)))] : []));
    clear(body).append(...(problem ? [h('p', { class: 'hint' }, problem)] : []), ...sections.map(section));
  }

  async function load() {
    const who = uuid;
    const r = await attempt(() => get(`${url}/inventory?uuid=${who}`));
    if (who !== uuid) return; // another player was picked meanwhile
    sections = r ? r.sections : [];
    draw();
    const ids = new Set();
    const collect = (list) => list.forEach((s) => s.items.forEach((i) => { if (!(i.id in icons)) ids.add(i.id); collect(i.inside); }));
    collect(sections);
    if (!ids.size) return;
    const found = await get(`${url}/icons?ids=${encodeURIComponent([...ids].join(','))}`).catch(() => null);
    if (!found) return;
    Object.assign(icons, found.icons);
    problem = found.problem;
    draw();
  }

  attempt(async () => {
    const { players } = await get(`${url}/inventories`);
    clear(people).append(...(players.length ? players.map((p) => h('button', { class: 'btn', title: `Saved ${when(p.saved)}`, onclick: (e) => {
      uuid = p.uuid; picked = null;
      people.querySelectorAll('button').forEach((b) => b.classList.toggle('primary', b === e.target));
      load();
    } }, p.name)) : [h('div', { class: 'empty' }, 'Nobody has played on this world yet.')]));
  });
  return { dispose() {} };
}
