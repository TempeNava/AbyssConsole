// What players carry: inventory, ender chest, mod slots and backpacks. Drag items, or right-click them.
import { get, post } from '../api.js';
import { h, clear, attempt, confirmBox, promptBox, copyText, when } from '../ui.js';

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
  const people = h('div', { class: 'row' }), tools = h('div', { class: 'stack' }), body = h('div', null, h('div', { class: 'empty' }, 'Pick a player to see what they carry.'));
  const search = h('input', { type: 'text', placeholder: 'Find an item', 'aria-label': 'Find an item', style: 'max-width:280px', oninput: draw });
  const hidden = new Set(); // mods switched off in the filter
  let uuid = null, sections = [], picked = null, icons = {}, problem = null, canUndo = false;
  let dragged = null, menu = null;
  const suggestions = h('datalist', { id: 'item-ids' });
  el.append(h('div', { class: 'section stack' }, h('h2', null, 'Players'), people,
    h('p', { class: 'hint' }, 'Drag items to move them: onto the same item to stack, onto another to swap. Right-click a slot for more. The player must be offline, and backpacks need the server stopped.')), tools, body, suggestions);

  const key = (item) => `${item.file}/${item.path.join('/')}`;
  const change = async (body_, done) => {
    if (await attempt(() => post(`${url}/inventory`, { uuid, ...body_ }), done)) { picked = null; await load(); }
  };

  const all = (list = sections) => list.flatMap((s) => [s, ...s.items.flatMap((i) => all(i.inside))]);
  const target = (item) => ({ file: item.file, path: item.path, id: item.id });
  const move = (item, to) => change({ action: 'move', ...target(item), to });
  const remove = async (item) => {
    if (await confirmBox(`Remove ${pretty(item.id)}?`, item.inside.length ? 'Everything inside it goes too.' : 'It disappears from the player.', 'Remove', true)) change({ action: 'remove', ...target(item) }, 'Removed');
  };
  const ask = async (title, value, then) => {
    const answer = await promptBox(title, 'Count', String(value), 'OK');
    if (answer !== null) then(Number(answer));
  };

  function closeMenu() { menu?.remove(); menu = null; }
  const outside = (e) => { if (menu && !menu.contains(e.target)) closeMenu(); };
  document.addEventListener('mousedown', outside);
  window.addEventListener('scroll', closeMenu, true);

  function showMenu(e, title, entries) {
    e.preventDefault();
    closeMenu();
    const from = e.currentTarget, rect = from.getBoundingClientRect();
    menu = h('div', { class: 'menu', role: 'menu', 'aria-label': title, onkeydown: (ev) => {
      const items = [...menu.querySelectorAll('button')], n = items.indexOf(document.activeElement);
      if (ev.key === 'Escape') { closeMenu(); from.focus(); }
      else if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') items[(n + (ev.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length].focus();
      else return;
      ev.preventDefault();
    } }, h('div', { class: 'menu-title' }, title),
    entries.filter(Boolean).map(([label, run, danger]) => h('button', { role: 'menuitem', class: danger ? 'danger' : null, onclick: () => { closeMenu(); run(); } }, label)));
    document.body.append(menu);
    // the keyboard menu key gives no pointer position
    const x = e.clientX || rect.left, y = e.clientY || rect.bottom;
    menu.style.left = `${Math.max(8, Math.min(x, innerWidth - menu.offsetWidth - 8))}px`;
    menu.style.top = `${Math.max(8, Math.min(y, innerHeight - menu.offsetHeight - 8))}px`;
    menu.querySelector('button').focus();
  }

  function itemMenu(e, item) {
    const parent = item.path.slice(0, -1);
    const other = (name) => item.file !== 'player' || parent.join('/') !== name;
    showMenu(e, pretty(item.id), [
      ['Set count…', () => ask(`How many ${pretty(item.id)}? (1 to 64)`, item.count, (count) => change({ action: 'set', ...target(item), count }, 'Count changed'))],
      item.count !== 64 && ['Fill to 64', () => change({ action: 'set', ...target(item), count: 64 }, 'Filled')],
      item.count > 1 && ['Split…', () => ask(`Move how many out of ${item.count}?`, Math.floor(item.count / 2), (count) => change({ action: 'split', ...target(item), count }, 'Split'))],
      ['Duplicate', () => change({ action: 'duplicate', ...target(item) }, 'Duplicated')],
      other('Inventory') && ['Move to inventory', () => move(item, { file: 'player', path: ['Inventory'], slot: null })],
      other('EnderItems') && ['Move to ender chest', () => move(item, { file: 'player', path: ['EnderItems'], slot: null })],
      item.inside.length > 0 && ['Open contents', () => { picked = key(item); draw(); body.querySelector('.details')?.scrollIntoView({ block: 'nearest' }); }],
      ['Copy item id', () => copyText(item.id)],
      ['Remove', () => remove(item), true],
    ]);
  }

  async function addAt(sec, slot) {
    const answer = await promptBox('Add an item', 'Item id, then a count if you want more than one', '', 'Add');
    const [id, count = '1'] = (answer || '').trim().split(/\s+/);
    if (id) change({ action: 'add', file: sec.file, path: sec.path, slot, id, count: Number(count) }, 'Added');
  }

  function slot(item, sec, number) {
    // dragging works onto every slot whose number is known
    const drop = {
      ondragover: (e) => { if (dragged) { e.preventDefault(); e.currentTarget.classList.add('over'); } },
      ondragleave: (e) => e.currentTarget.classList.remove('over'),
      ondrop: (e) => {
        e.preventDefault();
        const from = dragged; dragged = null;
        if (from && from !== item) move(from, { file: sec.file, path: sec.path, slot: number });
      },
    };
    if (!item) {
      return h('button', { class: 'slot', 'aria-label': `Empty slot ${number}`, ...drop,
        onclick: () => { // click an item, then an empty slot: the same as dragging, also on a touch screen
          const from = all().flatMap((s) => s.items).find((i) => key(i) === picked);
          if (from) move(from, { file: sec.file, path: sec.path, slot: number });
        },
        oncontextmenu: (e) => showMenu(e, 'Empty slot', [['Add item here…', () => addAt(sec, number)]]) });
    }
    const match = !hidden.has(modOf(item.id)) && item.id.replaceAll('_', ' ').includes(search.value.toLowerCase());
    const icon = icons[item.id], label = `${pretty(item.id)}${item.count > 1 ? `, ${item.count}` : ''} (${item.id})`;
    return h('button', { class: `slot full${match ? '' : ' off'}`, title: label, 'aria-label': label, 'data-id': item.id, 'aria-pressed': String(picked === key(item)),
      draggable: true, ...drop,
      ondragstart: (e) => { closeMenu(); dragged = item; e.dataTransfer.setData('text/plain', item.id); e.dataTransfer.effectAllowed = 'move'; },
      ondragend: () => { dragged = null; },
      oncontextmenu: (e) => itemMenu(e, item),
      onclick: () => { picked = picked === key(item) ? null : key(item); draw(); } },
    !icon ? h('em', null, pretty(item.id)) : icon.flat ? h('img', { src: icon.flat, alt: '', draggable: false }) : cube(icon),
    item.count > 1 && h('b', null, item.count), item.inside.length > 0 && h('i', { title: 'Holds items' }, '▣'));
  }

  function details(item) {
    const count = h('input', { type: 'number', min: 1, max: 64, value: item.count, style: 'width:90px', 'aria-label': 'Count' });
    return h('div', { class: 'panel stack details', style: 'margin:12px 0;max-width:720px' },
      h('div', null, h('h3', null, pretty(item.id)), h('div', { class: 'mono dim' }, item.id)),
      h('div', { class: 'row' }, count, h('button', { class: 'btn primary', onclick: () => change({ action: 'set', ...target(item), count: +count.value }, 'Count changed') }, 'Set count'),
        h('button', { class: 'btn danger', onclick: () => remove(item) }, 'Remove')),
      item.inside.map(section));
  }

  function adder(sec) {
    const id = h('input', { type: 'text', placeholder: 'minecraft:bread', list: 'item-ids', 'aria-label': 'Item id', style: 'max-width:240px' });
    const count = h('input', { type: 'number', min: 1, max: 64, value: 1, 'aria-label': 'Count', style: 'width:80px' });
    return h('div', { class: 'row', style: 'margin-top:8px' }, id, count,
      h('button', { class: 'btn', onclick: () => change({ action: 'add', file: sec.file, path: sec.path, id: id.value, count: +count.value }, 'Added') }, 'Add item'));
  }

  function section(sec) {
    const at = new Map(sec.items.map((i) => [i.slot, i]));
    const cell = (n) => slot(at.get(n), sec, n);
    const grid = (slots, cls = '') => h('div', { class: `slots ${cls}` }, slots);
    const range = (from, n) => Array.from({ length: n }, (_, i) => cell(from + i));
    const main = sec.kind === 'Inventory' || sec.kind === 'EnderItems';
    let grids;
    if (sec.kind === 'Inventory') {
      // helmet, chest, legs, boots, a gap, then the off hand
      grids = [h('div', { class: 'slots mc-top' }, [103, 102, 101, 100].map(cell), h('span'), cell(-106)),
        grid(range(9, 27)), grid(range(0, 9), 'hotbar')];
    } else if (sec.kind === 'EnderItems') grids = [grid(range(0, 27))];
    else if (sec.size) grids = [grid(range(0, sec.size))];
    else grids = [grid([...sec.items].sort((a, b) => (a.slot ?? 0) - (b.slot ?? 0)).map((i) => slot(i, sec, i.slot)))];
    const open = sec.items.find((i) => key(i) === picked);
    // a selected item may sit deeper, inside one of this section's items
    const holds = (i) => key(i) === picked || i.inside.some((s) => s.items.some(holds));
    const via = open || sec.items.find(holds);
    return h('div', { class: 'section' },
      h('div', { class: 'row', style: 'margin-bottom:8px' }, h('h2', null, sec.title),
        main && h('button', { class: 'btn small', onclick: () => change({ action: 'sort', file: sec.file, path: sec.path }, 'Sorted') }, 'Sort')),
      h('div', { class: 'mc' }, grids), main && adder(sec), via && details(via));
  }

  function draw() {
    const mods = new Set();
    const collect = (list) => list.forEach((s) => s.items.forEach((i) => { mods.add(modOf(i.id)); collect(i.inside); }));
    collect(sections);
    closeMenu();
    clear(tools).append(...(uuid ? [h('div', { class: 'row' }, search,
      h('button', { class: 'btn', disabled: !canUndo, onclick: () => change({ action: 'undo' }, 'Last change undone') }, 'Undo last change'),
      h('button', { class: 'btn', onclick: () => load() }, 'Reload')), h('div', { class: 'chips', style: 'margin-bottom:18px', role: 'group', 'aria-label': 'Show items from' },
      [...mods].sort().map((m) => h('button', { class: 'btn small', 'aria-pressed': String(!hidden.has(m)),
        onclick: () => { hidden.has(m) ? hidden.delete(m) : hidden.add(m); draw(); } }, m)))] : []));
    clear(body).append(...(problem ? [h('p', { class: 'hint' }, problem)] : []), ...sections.map(section));
  }

  async function load() {
    const who = uuid;
    const r = await attempt(() => get(`${url}/inventory?uuid=${who}`));
    if (who !== uuid) return; // another player was picked meanwhile
    sections = r ? r.sections : [];
    canUndo = Boolean(r?.undo);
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
  get(`${url}/items`).then((r) => clear(suggestions).append(...r.items.map((id) => h('option', { value: id })))).catch(() => {});
  return { dispose() { closeMenu(); document.removeEventListener('mousedown', outside); window.removeEventListener('scroll', closeMenu, true); } };
}
