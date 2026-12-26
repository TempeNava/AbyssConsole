// Start-up, the left rail and routing between views.
import { get } from './api.js';
import { h, clear, lamp, pref, pinnedFirst } from './ui.js';
import { mountJobs } from './components/jobs.js';
import * as login from './views/login.js';
import * as dashboard from './views/dashboard.js';
import * as server from './views/server.js';
import * as create from './views/create.js';
import * as settings from './views/settings.js';
import * as discord from './views/discord.js';
import * as files from './views/files.js';

const app = document.getElementById('app');
const ctx = { servers: [], info: {}, refreshServers: null, go: (hash) => { location.hash = hash; } };
let dispose = null, jobs = null, railTimer = null, rail = null, main = null, epoch = 0;

async function start() {
  stopApp();
  const session = await get('/api/session').catch(() => ({ auth: false, setup: true }));
  if (!session.auth) return login.mount(clear(app), session, start);
  ctx.info = await get('/api/info');
  buildShell();
  jobs = mountJobs(() => { ctx.refreshServers(); window.dispatchEvent(new Event('jobs-finished')); });
  ctx.jobs = jobs;
  await ctx.refreshServers();
  // "Open on start": only when the panel is opened without a page in the address
  const first = pref('startServer');
  if (!location.hash && ctx.servers.some((s) => s.name === first)) location.hash = `#/server/${first}`;
  route();
}

function stopApp() {
  epoch++;
  dispose?.(); dispose = null;
  clearTimeout(railTimer);
  jobs?.stop(); jobs = null;
}

function buildShell() {
  rail = h('aside', { class: 'rail' });
  main = h('main', { class: 'main', id: 'main' });
  clear(app).append(h('div', { class: 'shell' }, rail, main, h('div', { class: 'scrim', onclick: () => rail.classList.remove('open') })));
  ctx.refreshServers = async () => {
    const mine = epoch;
    try { ctx.servers = await get('/api/servers'); } catch { return; }
    if (mine === epoch) drawRail();
  };
  const poll = () => { railTimer = setTimeout(async () => { await ctx.refreshServers(); poll(); }, 5000); };
  poll();
}

const icon = (name) => h('span', { class: `ico ${name}`, 'aria-hidden': 'true' });

const label = (text) => h('span', { class: 'label', 'data-label': text }, text);

function drawRail() {
  const here = location.hash;
  const link = (hash, ...kids) => h('a', { class: 'item', href: hash, title: kids.map((k) => k.dataset?.label).find(Boolean), 'aria-current': here === hash || here.startsWith(hash + '/') ? 'page' : null, onclick: () => rail.classList.remove('open') }, ...kids);
  clear(rail).append(
    h('a', { class: 'brand', href: '#/', title: 'All servers' }, h('i'), label('AbyssConsole')),
    h('nav', null,
      h('div', { class: 'group' }, 'Servers'),
      ctx.servers.length ? pinnedFirst(ctx.servers).map((s) => link(`#/server/${s.name}`, h('span', { class: 'letter', 'aria-hidden': 'true' }, s.name[0].toUpperCase()), lamp(s.state), label(s.name), h('span', { class: 'meta' }, s.memory))) : h('div', { class: 'hint', style: 'padding:6px 10px' }, 'No servers yet.'),
      link('#/new', icon('new'), label('New'))),
    h('footer', null, link('#/files', icon('files'), label('Files')), link('#/discord', icon('discord'), label('Discord')), link('#/settings', icon('settings'), label('Settings')),
      h('button', { class: 'btn quiet', title: 'Log out', style: 'width:100%;text-align:left', onclick: async () => { await fetch('/api/logout', { method: 'POST', headers: { 'X-Panel': '1' } }); start(); } }, icon('logout'), label('Log out'))));
}

function route() {
  if (!main) return;
  dispose?.(); dispose = null;
  const [, view, a, b] = location.hash.split('/');
  const page = clear(main);
  page.append(h('button', { class: 'btn menu-button', 'aria-label': 'Menu', onclick: () => rail.classList.toggle('open') }, 'Menu'));
  const holder = h('div');
  page.append(holder);
  if (view === 'server' && a) dispose = server.mount(holder, ctx, a, b || 'overview');
  else if (view === 'new') dispose = create.mount(holder, ctx, a);
  else if (view === 'files') dispose = files.mount(holder, ctx, decodeURIComponent(a || ''));
  else if (view === 'discord') dispose = discord.mount(holder, ctx);
  else if (view === 'settings') dispose = settings.mount(holder, ctx, a);
  else dispose = dashboard.mount(holder, ctx);
  drawRail();
  window.scrollTo(0, 0);
}

// Ctrl+A inside a log or output box selects that box, not the whole page.
document.addEventListener('keydown', (e) => {
  if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 'a' || e.target.matches('input, textarea')) return;
  const at = getSelection().anchorNode, box = (at?.nodeType === 1 ? at : at?.parentElement)?.closest('pre, .console');
  if (box) { e.preventDefault(); getSelection().selectAllChildren(box); }
});
document.addEventListener('keydown', (e) => e.key === 'Escape' && rail?.classList.remove('open'));
window.addEventListener('hashchange', route);
window.addEventListener('logged-out', start);
start();
