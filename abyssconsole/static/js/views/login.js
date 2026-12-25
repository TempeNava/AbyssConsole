import { get, post } from '../api.js';
import { h } from '../ui.js';
import { mountPublic } from '../components/public.js';

export async function mount(el, session, done) {
  const message = h('p', { class: 'hint', role: 'alert', style: 'color:var(--red);min-height:1.4em' });
  const password = h('input', { type: 'password', autocomplete: 'current-password', required: true });
  const form = h('form', { onsubmit: async (e) => {
    e.preventDefault();
    message.textContent = '';
    try { await post('/api/login', { password: password.value }); shared?.stop(); backdrop?.remove(); done(); }
    catch (err) { message.textContent = err.message; password.select(); }
  } },
  session.setup
    ? [h('label', { class: 'field' }, h('span', null, 'Password'), password), message, h('button', { class: 'btn primary', style: 'width:100%' }, 'Log in')]
    : h('p', null, 'No password is set yet. On the laptop, run ', h('code', null, 'abyssconsole setup'), ' and then reload this page.'));
  const brand = () => [h('span', { class: 'mark' }), h('span', { class: 'wordmark' }, 'AbyssConsole')];

  let backdrop = null, shared = null;
  const list = await get('/api/public').catch(() => []);
  if (!list.length) { // nothing is shared: the login is all there is
    el.append(h('div', { class: 'login' }, h('div', { class: 'panel' }, h('div', { class: 'pub-bar', style: 'margin-bottom:20px' }, brand()), form)));
    return password.focus();
  }
  const close = () => { backdrop.remove(); backdrop = null; };
  const open = () => {
    backdrop = h('div', { class: 'backdrop', onmousedown: (e) => e.target === backdrop && close(), onkeydown: (e) => e.key === 'Escape' && close() },
      h('div', { class: 'modal', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Owner login' }, h('h2', null, 'Owner login'), form));
    document.body.append(backdrop);
    password.focus();
  };
  const cards = h('div');
  el.append(h('div', { class: 'pub' }, h('header', { class: 'pub-bar' }, brand(), h('button', { class: 'btn quiet', onclick: open }, 'Owner login')), h('main', null, cards)));
  shared = mountPublic(cards);
}
