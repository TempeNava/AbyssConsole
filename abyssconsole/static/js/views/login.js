import { post } from '../api.js';
import { h } from '../ui.js';
import { mountPublic } from '../components/public.js';

export function mount(el, session, done) {
  const message = h('p', { class: 'hint', role: 'alert', style: 'color:var(--red);min-height:1.4em' });
  const password = h('input', { type: 'password', autocomplete: 'current-password', required: true });
  const form = h('form', { onsubmit: async (e) => {
    e.preventDefault();
    message.textContent = '';
    try { await post('/api/login', { password: password.value }); done(); }
    catch (err) { message.textContent = err.message; password.select(); }
  } },
  h('div', { class: 'plate' }, h('span', { class: 'lamp active' }), h('code', { style: 'font-size:1.2rem' }, 'AbyssConsole')),
  session.setup
    ? [h('label', { class: 'field' }, h('span', null, 'Password'), password), message, h('button', { class: 'btn primary', style: 'width:100%' }, 'Log in')]
    : h('p', null, 'No password is set yet. On the laptop, run ', h('code', null, 'abyssconsole setup'), ' and then reload this page.'));
  const shared = h('div', { class: 'stack' });
  el.append(h('div', { class: 'login' }, h('div', { class: 'stack' }, shared, form)));
  mountPublic(shared, (any) => any || password.focus()); // no phone keyboard over the server cards
}
