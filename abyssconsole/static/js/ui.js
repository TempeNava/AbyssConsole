import { post } from './api.js';
// Small helpers for building the page without innerHTML, so names from servers can never run as code.
// Let append() ignore null and false, so `cond && element` works anywhere and never prints "false".
const nativeAppend = Element.prototype.append;
Element.prototype.append = function (...kids) { nativeAppend.apply(this, kids.flat(Infinity).filter((c) => c != null && c !== false)); };

export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === false || value == null) continue;
    if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (key === 'class') el.className = value;
    else if (key === 'value') el.value = value;
    else if (key in el && key !== 'list' && key !== 'type') el[key] = value;
    else el.setAttribute(key, value === true ? '' : value);
  }
  el.append(...children.flat(Infinity).filter((c) => c != null && c !== false));
  return el;
}

export const clear = (el) => { el.replaceChildren(); return el; };

export function bytes(n) {
  if (n == null) return '-';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0;
  while (n >= 1000 && i < units.length - 1) { n /= 1000; i++; }
  return `${i ? n.toFixed(1) : n} ${units[i]}`;
}

export function duration(seconds) {
  if (seconds == null) return '-';
  const d = Math.floor(seconds / 86400), hr = Math.floor(seconds % 86400 / 3600), m = Math.floor(seconds % 3600 / 60);
  return d ? `${d} d ${hr} h` : hr ? `${hr} h ${m} min` : `${m} min`;
}

// Estonian style everywhere: dd/mm/yyyy and a 24-hour clock, whatever language the browser uses.
const two = (n) => String(n).padStart(2, '0');
export const dayMonth = (epoch) => { const d = new Date(epoch * 1000); return `${two(d.getDate())}/${two(d.getMonth() + 1)}`; };
export const date = (epoch) => `${dayMonth(epoch)}/${new Date(epoch * 1000).getFullYear()}`;
export const clock = (epoch, seconds) => { const d = new Date(epoch * 1000); return `${two(d.getHours())}:${two(d.getMinutes())}${seconds ? `:${two(d.getSeconds())}` : ''}`; };
export const when = (epoch) => `${date(epoch)} ${clock(epoch)}`;
// "2026-12-25" inside any text, such as a log or backup file name, becomes 25/12/2026. For display only.
export const isoDates = (text) => String(text).replace(/(\d{4})-(\d\d)-(\d\d)/g, '$3/$2/$1');

// pinned servers come first; remembered in this browser
export function savedPins() {
  try { return JSON.parse(localStorage.getItem('pins')).filter((p) => typeof p === 'string'); } catch { return []; }
}
export const pinnedFirst = (servers, pins = savedPins()) => [...servers].sort((a, b) => pins.includes(b.name) - pins.includes(a.name));

export const STATE_TEXT = { active: 'Online', activating: 'Starting', deactivating: 'Stopping', inactive: 'Stopped', failed: 'Crashed' };
export const lamp = (state) => h('span', { class: `lamp ${state}`, title: STATE_TEXT[state] || state, role: 'img', 'aria-label': STATE_TEXT[state] || state });

export function toast(message, kind = '') {
  const el = h('div', { class: `toast ${kind}`, role: 'status' }, message);
  document.getElementById('toasts').append(el);
  setTimeout(() => el.remove(), kind === 'error' ? 8000 : 4000);
}

// Run an action and show its error as a toast. Returns undefined when it failed.
export async function attempt(action, success) {
  try {
    const result = await action();
    if (success) toast(success, 'ok');
    return result ?? true;
  } catch (e) {
    toast(e.message, 'error');
  }
}

// A busy button: disabled while its action runs.
export function actionButton(label, action, cls = 'btn', success) {
  const button = h('button', { class: cls, type: 'button' }, label);
  button.addEventListener('click', async () => {
    button.disabled = true;
    try { await attempt(action, success); } finally { button.disabled = false; }
  });
  return button;
}

function overlay(build) {
  return new Promise((resolve) => {
    const previous = document.activeElement;
    const close = (value) => { backdrop.remove(); previous?.focus?.(); resolve(value); };
    const backdrop = h('div', { class: 'backdrop', onmousedown: (e) => e.target === backdrop && close(null) });
    const modal = h('div', { class: 'modal', role: 'dialog', 'aria-modal': 'true' }, build(close));
    backdrop.append(modal);
    backdrop.addEventListener('keydown', (e) => e.key === 'Escape' && close(null));
    document.body.append(backdrop);
    (modal.querySelector('input,select') || modal.querySelector('.btn.primary,.btn.danger') || modal.querySelector('button'))?.focus();
  });
}

// Replaces confirm(). Resolves true or false.
export const confirmBox = (title, text, action = 'Confirm', danger = false) => overlay((close) => [
  h('h2', null, title), h('p', { class: 'dim' }, text),
  h('div', { class: 'row end' },
    h('button', { class: 'btn', onclick: () => close(false) }, 'Cancel'),
    h('button', { class: `btn ${danger ? 'danger solid' : 'primary'}`, onclick: () => close(true) }, action)),
]).then(Boolean);

// Asks for a line of text. Resolves the text or null.
export const promptBox = (title, label, value = '', action = 'OK') => overlay((close) => {
  const input = h('input', { type: 'text', value, onkeydown: (e) => e.key === 'Enter' && close(input.value) });
  return [h('h2', null, title), h('label', { class: 'field' }, h('span', null, label), input),
    h('div', { class: 'row end' }, h('button', { class: 'btn', onclick: () => close(null) }, 'Cancel'),
      h('button', { class: 'btn primary', onclick: () => close(input.value) }, action))];
});

// Dangerous actions: the person must type the name.
export const typeToConfirm = (title, text, word, action) => overlay((close) => {
  const input = h('input', { type: 'text', placeholder: word, autocomplete: 'off' });
  const go = h('button', { class: 'btn danger solid', disabled: true, onclick: () => close(true) }, action);
  input.addEventListener('input', () => { go.disabled = input.value !== word; });
  return [h('h2', null, title), h('p', { class: 'dim' }, text),
    h('label', { class: 'field' }, h('span', null, `Type ${word} to confirm`), input),
    h('div', { class: 'row end' }, h('button', { class: 'btn', onclick: () => close(false) }, 'Cancel'), go)];
}).then(Boolean);

export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); }
  catch { // clipboard needs https or localhost; fall back to a hidden field
    const field = h('textarea', { value: text, style: 'position:fixed;opacity:0' });
    document.body.append(field); field.select(); document.execCommand('copy'); field.remove();
  }
  toast('Copied', 'ok');
}

// Numbers for people: 3 h 20 min, 1,234,567.
export function hm(seconds) {
  if (seconds == null) return '-';
  const h = Math.floor(seconds / 3600), m = Math.floor(seconds % 3600 / 60);
  return h ? `${h.toLocaleString()} h ${m} min` : `${m} min`;
}
export const num = (n) => (n == null ? '-' : Number(n).toLocaleString());

// A row of buttons where one is chosen. `options` is [[value, label]].
export function segmented(label, options, value, onchange) {
  const row = h('div', { class: 'seg', role: 'group', 'aria-label': label }, options.map(([v, text]) =>
    h('button', { type: 'button', 'data-v': v, 'aria-pressed': String(v === value), onclick: () => {
      for (const b of row.children) b.setAttribute('aria-pressed', String(b.dataset.v === String(v)));
      onchange(v);
    } }, text)));
  return row;
}

export const icon = (name) => h('i', { class: `ico ${name}`, 'aria-hidden': 'true' });
export const loaderName = (kind) => (kind || '').replace('AUTO_', '').toLowerCase().replace(/^./, (c) => c.toUpperCase());
export const loaderGlyph = (kind) => h('i', { class: `glyph ${/^(VANILLA|PAPER|FABRIC|FORGE|NEOFORGE)$/.test(kind) ? kind.toLowerCase() : 'modpack'}`, 'aria-hidden': 'true' });

// The three dots: a small menu under the button. `items` is [[label, onclick, class]].
export function moreButton(label, items) {
  const button = h('button', { class: 'btn kebab', type: 'button', 'aria-label': label, title: label, 'aria-haspopup': 'menu' }, '⋮');
  button.addEventListener('click', () => {
    const close = (refocus) => { menu.remove(); removeEventListener('pointerdown', outside, true); removeEventListener('hashchange', close); removeEventListener('scroll', close, true); if (refocus === true) button.focus(); };
    const outside = (e) => { if (!menu.contains(e.target)) close(); };
    const menu = h('div', { class: 'menu', role: 'menu', onkeydown: (e) => e.key === 'Escape' && close(true) },
      items.map(([text, run, cls]) => h('button', { type: 'button', role: 'menuitem', class: cls || '', onclick: () => { close(); run(); } }, text)));
    document.body.append(menu);
    const at = button.getBoundingClientRect();
    menu.style.top = `${Math.min(at.bottom + 4, innerHeight - menu.offsetHeight - 8)}px`;
    menu.style.left = `${Math.max(8, at.right - menu.offsetWidth)}px`;
    addEventListener('pointerdown', outside, true); addEventListener('hashchange', close); addEventListener('scroll', close, true);
    menu.querySelector('button').focus();
  });
  return button;
}

// The server's own icon (the one Minecraft shows in its server list), or the loader's symbol. A click changes it.
export function serverBadge(s, changed) {
  const pick = h('input', { type: 'file', accept: 'image/*', hidden: true, onchange: async () => {
    const file = pick.files[0];
    pick.value = '';
    if (!file) return;
    await attempt(async () => {
      const image = await createImageBitmap(file).catch(() => { throw new Error('That file is not a picture.'); });
      const canvas = h('canvas', { width: 64, height: 64 }), side = Math.min(image.width, image.height);
      canvas.getContext('2d').drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, 64, 64);
      await post(`/api/servers/${s.name}/icon`, { png: canvas.toDataURL('image/png').split(',')[1] });
      changed?.();
    }, 'Icon saved. Players see it after the next restart.');
  } });
  return h('span', { class: 'badge-wrap' }, h('button', { type: 'button', class: 'icon-box', title: 'Change server icon', 'aria-label': `Change the icon of ${s.name}`, onclick: () => pick.click() },
    s.icon ? h('img', { src: `/api/servers/${s.name}/icon?v=${s.icon}`, alt: '' }) : loaderGlyph(s.kind)), pick);
}

// Choices kept in this browser only.
export const pref = (key, fallback) => { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } };
export function setPref(key, value) {
  try { if (value) localStorage.setItem(key, value); else localStorage.removeItem(key); } catch { /* private window */ }
  window.applyLook();
}

// True while text inside el is selected. Redrawing it then would drop the selection.
export const selecting = (el) => !getSelection().isCollapsed && el.contains(getSelection().anchorNode);
