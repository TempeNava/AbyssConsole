// One server: the header with power buttons, the tab bar and the active tab.
import { get, post } from '../api.js';
import { h, clear, lamp, STATE_TEXT, attempt, confirmBox, toast } from '../ui.js';
import * as overview from '../tabs/overview.js';
import * as inventory from '../tabs/inventory.js';
import * as consoleTab from '../tabs/console.js';
import * as players from '../tabs/players.js';
import * as world from '../tabs/world.js';
import * as statistics from '../tabs/statistics.js';
import * as backups from '../tabs/backups.js';
import * as mods from '../tabs/mods.js';
import * as configs from '../tabs/configs.js';
import * as options from '../tabs/options.js';
import * as update from '../tabs/update.js';

const TABS = [['overview', 'Overview', overview], ['console', 'Console', consoleTab], ['players', 'Players', players], ['inventory', 'Inventories', inventory], ['statistics', 'Statistics', statistics],
  ['world', 'World', world], ['backups', 'Backups', backups], ['mods', 'Mods', mods], ['configs', 'Config files', configs], ['options', 'Options', options], ['update', 'Update', update]];

// Start, stop or restart, with the questions that go with it. False when nothing was sent.
export async function powerServer(name, action) {
  if (action === 'stop' && !await confirmBox(`Stop ${name}?`, 'The world is saved first. Players are disconnected.', 'Stop server', true)) return false;
  try { await post(`/api/servers/${name}/${action}`); }
  catch (e) {
    const clash = e.data?.conflicts;
    if (!clash) { toast(e.message, 'error'); return false; }
    if (!await confirmBox('Another server is running', `${clash.join(', ')} uses the same ports, so only one can run. Stop it and start ${name}?`, 'Stop it and start')) return false;
    return Boolean(await attempt(() => post(`/api/servers/${name}/${action}`, { stop_others: true })));
  }
  return true;
}

export function mount(el, ctx, name, tab) {
  const header = h('div', { class: 'head' });
  const content = h('div', null, h('div', { class: 'empty' }, 'Loading...'));
  const tabs = h('nav', { class: 'tabs', 'aria-label': 'Server sections' }, TABS.map(([id, label]) =>
    h('a', { href: `#/server/${name}/${id}`, 'aria-current': id === tab ? 'page' : null }, label)));
  el.append(h('div', { class: 'top' }, header, tabs), content);
  // on a narrow screen the tabs scroll sideways: keep the open one in view
  requestAnimationFrame(() => tabs.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' }));

  const current = TABS.find(([id]) => id === tab) || TABS[0];
  let data = null, tabApi = null, timer, alive = true;

  async function power(action) {
    const buttons = [...header.querySelectorAll('button')];
    buttons.forEach((b) => { b.disabled = true; }); // no double clicks while the request is on its way
    if (await powerServer(name, action)) { ctx.jobs.refresh(); setTimeout(() => { refresh(); ctx.refreshServers(); }, 800); }
    else drawHeader();
  }

  async function forceClose() {
    if (!await confirmBox(`Force close ${name}?`, 'The server is killed without saving. Changes since the last autosave are lost.', 'Force close', true)) return;
    await attempt(() => post(`/api/servers/${name}/kill`), 'Server closed');
    refresh(); ctx.refreshServers();
  }

  function drawHeader() {
    const state = data.state, up = state === 'active' || state === 'activating', stopping = state === 'deactivating';
    const force = h('button', { class: 'btn danger', onclick: forceClose }, 'Force close');
    clear(header).append(h('h1', null, lamp(state), name, h('span', { class: 'dim', style: 'font-size:1rem;font-weight:400' }, STATE_TEXT[state] || state)),
      up ? [h('button', { class: 'btn', onclick: () => power('restart') }, 'Restart'), h('button', { class: 'btn danger', onclick: () => power('stop') }, 'Stop'), force]
        : stopping ? [h('button', { class: 'btn', disabled: true }, 'Stopping...'), force]
        : h('button', { class: 'btn primary', onclick: () => power('start') }, state === 'failed' ? 'Start again' : 'Start'));
  }

  async function refresh() {
    clearTimeout(timer);
    try { data = await get(`/api/servers/${name}`); }
    catch (e) { if (alive) { clear(el).append(h('div', { class: 'empty' }, e.status === 404 ? 'This server does not exist (any more).' : e.message), h('a', { href: '#/' }, 'Back to all servers')); } return; }
    if (!alive) return;
    drawHeader();
    if (!tabApi) tabApi = current[2].mount(clear(content), data, ctx) || {};
    else tabApi.update?.(data);
    timer = setTimeout(refresh, 5000);
  }
  refresh();
  return () => { alive = false; clearTimeout(timer); tabApi?.dispose?.(); };
}
