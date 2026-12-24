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

export function when(epoch) {
  return new Date(epoch * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
}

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

// True while text inside el is selected. Redrawing it then would drop the selection.
export const selecting = (el) => !getSelection().isCollapsed && el.contains(getSelection().anchorNode);
