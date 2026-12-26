// Panel settings: a menu on the left, one subject at a time.
import { get, post } from '../api.js';
import { h, clear, attempt, confirmBox, segmented, icon, pref, setPref, bytes } from '../ui.js';

const SECTIONS = [['appearance', 'Appearance', 'overview', 'How the panel looks on this device'],
  ['behaviour', 'Behaviour', 'options', 'How the panel acts on this device'],
  ['servers', 'Servers', 'world', 'Downloads and updates, for all your servers'],
  ['public', 'Public page', 'players', 'What people without the password see and may do'],
  ['security', 'Security', 'lock', 'Password and logged-in devices'],
  ['about', 'About', 'terminal', 'Version, laptop and help']];
const ACCENTS = [['', 'Blue', '#4d7cff'], ['violet', 'Violet', '#7c3aed'], ['green', 'Green', '#047857'], ['amber', 'Amber', '#b45309'], ['pink', 'Pink', '#be185d']];
const BUTTONS = ['start', 'restart', 'stop'];

const row = (title, help, control) => h('div', { class: 'setting' }, h('div', null, h('b', null, title), help && h('div', { class: 'dim small' }, help)), control);
const card = (title, ...rows) => h('div', { class: 'section' }, title && h('h2', null, title), rows);
const choice = (label, key, options) => segmented(label, options, pref(key, ''), (v) => setPref(key, v));
const toggle = (label, key) => h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: Boolean(pref(key)), 'aria-label': label, onchange: (e) => setPref(key, e.target.checked ? '1' : '') }));

function appearance() {
  const swatches = h('div', { class: 'swatches', role: 'group', 'aria-label': 'Accent colour' }, ACCENTS.map(([value, name, colour]) =>
    h('button', { type: 'button', style: `--swatch:${colour}`, title: name, 'aria-label': name, 'aria-pressed': String(pref('accent', '') === value), onclick: (e) => {
      setPref('accent', value);
      for (const b of swatches.children) b.setAttribute('aria-pressed', String(b === e.currentTarget));
    } })));
  return [card(null,
    row('Theme', 'Auto follows the computer.', choice('Theme', 'theme', [['', 'Auto'], ['dark', 'Dark'], ['light', 'Light']])),
    row('Accent colour', 'Main buttons, switches and highlights.', swatches),
    row('Text size', null, choice('Text size', 'size', [['small', 'Small'], ['', 'Normal'], ['large', 'Large']])),
    row('Page width', 'Centred keeps lines shorter on a wide screen.', choice('Page width', 'width', [['', 'Whole window'], ['centred', 'Centred']])))];
}

function behaviour(ctx) {
  const start = h('select', { 'aria-label': 'Open on start', onchange: () => setPref('startServer', start.value) },
    h('option', { value: '' }, 'All servers'), ctx.servers.map((s) => h('option', { value: s.name, selected: s.name === pref('startServer') }, s.name)));
  return [card(null,
    row('Open on start', 'The page you see when you open the panel.', start),
    row('Ask before restarting', 'Stop and Force close always ask.', toggle('Ask before restarting', 'confirmRestart')),
    row('Small server menu', 'Show only icons in the menu beside a server.', toggle('Small server menu', 'fold')),
    row('Performance graph opens at', null, choice('Graph range', 'range', [['60', '1m'], ['', '5m'], ['1800', '30m'], ['3600', '1h'], ['14400', '4h']])))];
}

function downloads(ctx) {
  const key = h('input', { type: 'password', placeholder: ctx.info.cf_key ? 'A key is saved. Paste a new one to replace it.' : 'Paste your CurseForge API key', autocomplete: 'off', 'aria-label': 'CurseForge API key' });
  const keep = h('input', { type: 'text', value: ctx.info.keep_mods.join(', '), 'aria-label': 'Mods kept on update' });
  return [card(null,
    row('CurseForge API key', 'Needed for CurseForge servers. Free at console.curseforge.com, stored only on this laptop.', key),
    row('Mods kept on update', 'Parts of jar names, with commas. These survive an update from a zip.', keep),
    row('Downloads folder', 'Where uploads and downloads go.', h('code', null, ctx.info.downloads)),
    h('div', { class: 'row end' }, h('button', { class: 'btn primary', onclick: () => attempt(async () => {
      await post('/api/settings', { cf_key: key.value, keep_mods: keep.value.split(',').map((m) => m.trim()).filter(Boolean) });
      key.value = '';
      ctx.info = await get('/api/info');
    }, 'Saved') }, 'Save')))];
}

function sharing() {
  const root = h('div', null, h('div', { class: 'empty' }, 'Loading...'));
  get('/api/public-settings').then((p) => {
    const servers = p.servers.map((name) => {
      const boxes = Object.entries(p.keys).map(([key, label]) => ({ key, label, box: h('input', { type: 'checkbox', checked: p.shared[name]?.includes(key) }) }));
      const group = (title, list) => [h('h3', null, title), list.map(({ label, box }) => h('label', { class: 'check' }, box, h('span', null, label)))];
      const all = (on) => h('button', { type: 'button', class: 'btn small', onclick: () => boxes.filter((b) => !BUTTONS.includes(b.key)).forEach((b) => { b.box.checked = on; }) }, on ? 'Show all' : 'Show nothing');
      return { name, boxes, el: h('div', { class: 'section stack' }, h('h2', null, name), h('div', { class: 'row' }, all(true), all(false)),
        group('Visitors can see', boxes.filter((b) => !BUTTONS.includes(b.key))), group('Visitors can press', boxes.filter((b) => BUTTONS.includes(b.key)))) };
    });
    const save = () => attempt(() => post('/api/public-settings', {
      shared: Object.fromEntries(servers.map((s) => [s.name, s.boxes.filter((b) => b.box.checked).map((b) => b.key)])) }), 'Public page saved');
    clear(root).append(
      h('div', { class: 'row between', style: 'margin-bottom:14px' }, h('p', { class: 'dim' }, 'Anyone with this panel\'s link sees what is ticked, without the password.'),
        h('button', { class: 'btn primary', onclick: save }, 'Save public page')),
      servers.length ? h('div', { class: 'columns' }, servers.map((s) => s.el)) : h('div', { class: 'empty' }, 'No servers yet.'));
  }).catch((e) => clear(root).append(h('div', { class: 'empty' }, e.message)));
  return [root];
}

function security() {
  const pw = (label, auto) => h('input', { type: 'password', autocomplete: auto, 'aria-label': label });
  const old = pw('Current password', 'current-password'), next = pw('New password', 'new-password'), again = pw('New password again', 'new-password');
  const password = h('form', { class: 'section', onsubmit: (e) => {
    e.preventDefault();
    attempt(async () => {
      if (next.value !== again.value) throw new Error('The two new passwords are not the same.');
      await post('/api/password', { old: old.value, new: next.value });
      password.reset();
    }, 'Password changed. Other devices are logged out.');
  } }, h('h2', null, 'Change password'),
  row('Current password', null, old), row('New password', 'At least 8 characters.', next), row('New password again', null, again),
  h('div', { class: 'row end' }, h('button', { class: 'btn primary', type: 'submit' }, 'Change password')));
  return [password, card('Devices', row('Log out other devices', 'Phones and computers that are logged in must enter the password again. This one stays.',
    h('button', { class: 'btn danger', onclick: async () => {
      if (await confirmBox('Log out other devices?', 'Every other phone and computer is logged out.', 'Log them out', true)) await attempt(() => post('/api/logout-others', {}), 'Other devices are logged out');
    } }, 'Log them out')))];
}

function about(ctx) {
  const laptop = h('span', { class: 'dim' }, '...');
  get('/api/system').then((s) => { laptop.textContent = `${bytes(s.mem_total)} memory, ${bytes(s.disk_free)} free on disk`; }).catch(() => { laptop.textContent = 'Unknown'; });
  return [card(null,
    row('AbyssConsole', null, h('span', null, ctx.info.version)),
    row('This laptop', null, laptop),
    row('Update', 'Run this in a terminal on the laptop.', h('code', null, 'abyssconsole self-update')),
    row('Forgot the password?', 'Run this on the laptop.', h('code', null, 'abyssconsole passwd')))];
}

const PAGES = { appearance, behaviour, servers: downloads, public: sharing, security, about };

export function mount(el, ctx, section) {
  const current = SECTIONS.find(([id]) => id === section) || SECTIONS[0];
  el.append(h('div', { class: 'head' }, h('h1', null, 'Settings')),
    h('div', { class: 'shell-server prefs' },
      h('nav', { class: 'side', 'aria-label': 'Settings sections' }, SECTIONS.map(([id, label, ico]) =>
        h('a', { href: `#/settings/${id}`, 'aria-current': id === current[0] ? 'page' : null }, icon(ico), h('span', null, label)))),
      h('section', { class: 'pane' }, h('h2', null, current[1]), h('p', { class: 'dim sub' }, current[3]),
        h('div', { class: current[0] === 'public' ? '' : 'narrow' }, PAGES[current[0]](ctx)))));
}
