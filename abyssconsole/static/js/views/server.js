// One server: the header with power buttons, the tab bar and the active tab.
import { get, post } from '../api.js';
import { h, clear, attempt, confirmBox, toast, copyText, icon, loaderName, serverBadge, pref, STATE_TEXT } from '../ui.js';
import * as performance_ from '../tabs/performance.js';
import * as scheduler from '../tabs/scheduler.js';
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

// id, menu label, module, heading, what the page is for
const TABS = [
  ['overview', 'Overview', overview, 'Overview', 'How the server is doing and how to join it'],
  ['performance', 'Performance', performance_, 'Server performance', 'CPU and memory while it runs'],
  ['console', 'Console', consoleTab, 'Console', 'The server log and game commands'],
  ['players', 'Players', players, 'Player management', 'Who is online, the whitelist, operators and bans'],
  ['inventory', 'Inventories', inventory, 'Inventories', 'Look into and change what players carry'],
  ['statistics', 'Statistics', statistics, 'Statistics', 'Play time and records from the world'],
  ['world', 'World', world, 'World', 'Pre-generate and manage the world'],
  ['backups', 'Backups', backups, 'Backups', 'Create, schedule and restore copies of the world'],
  ['scheduler', 'Scheduler', scheduler, 'Task scheduler', 'Run commands, restarts and backups on a timer'],
  ['mods', 'Mods', mods, 'Mods', 'Add, switch off or remove mods'],
  ['configs', 'Config files', configs, 'Config files', 'Edit the settings of the server and its mods'],
  ['options', 'Settings', options, 'Server settings', 'Gameplay, memory, extras, copy and delete'],
  ['update', 'Update', update, 'Update', 'Move to a newer version of the pack'],
];

// The side menu, in groups so a page is quick to find
const GROUPS = [['Server', ['overview', 'performance', 'console']], ['Players', ['players', 'inventory', 'statistics']],
  ['Content', ['world', 'mods', 'configs']], ['Upkeep', ['backups', 'scheduler', 'update', 'options']]];

// Start, stop or restart, with the questions that go with it. False when nothing was sent.
export async function powerServer(name, action) {
  if (action === 'restart' && pref('confirmRestart') && !await confirmBox(`Restart ${name}?`, 'Players are disconnected for a few minutes.', 'Restart')) return false;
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
  // a Paper server has plugins, not mods
  const plugins = ctx.servers.find((s) => s.name === name)?.plugins;
  const tabs = plugins ? TABS.map((t) => t[0] === 'mods' ? ['mods', 'Plugins', t[2], 'Plugins', 'Add, switch off or remove plugins']
    : t[0] === 'configs' ? [...t.slice(0, 4), 'Edit the settings of the server and its plugins'] : t) : TABS;
  const current = tabs.find(([id]) => id === tab) || tabs[0];
  const header = h('div', { class: 'hero' });
  const content = h('div', null, h('div', { class: 'empty' }, 'Loading...'));
  const badge = h('span', { class: 'count', hidden: true });
  const item = (href, ico, label, extra, on) => h('a', { href, title: label, 'aria-current': on ? 'page' : null }, icon(ico), h('span', null, label), extra);
  const fold = h('button', { type: 'button', class: 'fold', title: 'Collapse or open the menu' }, icon('collapse'), h('span', null, 'Collapse'));
  const files = `#/files/${encodeURIComponent(name)}`;
  const side = h('nav', { class: 'side', 'aria-label': 'Server sections' },
    GROUPS.map(([group, ids]) => h('div', { class: 'group', role: 'group', 'aria-label': group }, h('b', null, group),
      ids.map((id) => tabs.find(([tabId]) => tabId === id)).map(([id, label]) => item(`#/server/${name}/${id}`, id === 'console' ? 'terminal' : id, label, id === 'players' && badge, id === current[0])),
      group === 'Content' && item(files, 'files', 'Server files'))),
    fold);
  // phones: one list to pick from instead of a menu that scrolls out of sight
  const jump = h('select', { class: 'jump', 'aria-label': 'Server section', onchange: () => ctx.go(jump.value) },
    GROUPS.map(([group, ids]) => h('optgroup', { label: group },
      ids.map((id) => h('option', { value: `#/server/${name}/${id}`, selected: id === current[0] }, tabs.find(([tabId]) => tabId === id)[1])),
      group === 'Content' && h('option', { value: files }, 'Server files'))));
  const shell = h('div', { class: 'shell-server' }, side,
    h('section', { class: 'pane' }, h('h2', null, current[3]), h('p', { class: 'dim sub' }, current[4]), content));
  const setFold = (on) => { shell.classList.toggle('folded', on); fold.setAttribute('aria-expanded', String(!on)); };
  try { setFold(localStorage.getItem('fold') === '1'); } catch { setFold(false); }
  fold.addEventListener('click', () => {
    const on = !shell.classList.contains('folded');
    setFold(on);
    try { localStorage.setItem('fold', on ? '1' : ''); } catch { /* private window */ }
  });
  el.append(header, jump, shell);

  let data = null, tabApi = null, timer, alive = true;

  async function power(action) {
    document.activeElement?.blur();
    const buttons = [...header.querySelectorAll('button')];
    buttons.forEach((b) => { b.disabled = true; }); // no double clicks while the request is on its way
    if (await powerServer(name, action)) { ctx.jobs.refresh(); setTimeout(() => { refresh(); ctx.refreshServers(); }, 800); }
    else drawHeader();
  }

  async function forceClose() {
    document.activeElement?.blur();
    if (!await confirmBox(`Force close ${name}?`, 'The server is killed without saving. Changes since the last autosave are lost.', 'Force close', true)) return;
    await attempt(() => post(`/api/servers/${name}/kill`), 'Server closed');
    refresh(); ctx.refreshServers();
  }

  function drawHeader() {
    const state = data.state, up = state === 'active' || state === 'activating', stopping = state === 'deactivating';
    if (header.contains(document.activeElement)) return; // a redraw would take the keyboard focus away
    const button = (label, cls, onclick) => h('button', { class: `btn ${cls}`, onclick }, label);
    const running = up || stopping;
    const force = h('button', { class: 'btn danger', disabled: !running, title: running ? 'Kill the server without saving' : 'Only while the server is running', onclick: forceClose }, 'Force close');
    clear(header).append(h('a', { class: 'btn back', href: '#/', 'aria-label': 'Back to all servers' }, icon('back')),
      serverBadge(data, () => { document.activeElement?.blur(); refresh(); }),
      h('div', { class: 'who' }, h('h1', null, name, h('span', { class: `pill ${state}` }, STATE_TEXT[state] || state)),
        h('div', { class: 'dim' }, [loaderName(data.kind), data.version].filter(Boolean).join(' · ')),
        data.address && h('div', { class: 'dim small' }, 'Java: ', h('span', { class: 'mono' }, data.address))),
      h('div', { class: 'actions' }, data.address && button('Join', 'primary', () => copyText(data.address)),
      up ? [button('Restart', '', () => power('restart')), button('Stop', 'danger solid', () => power('stop')), force]
        : stopping ? [h('button', { class: 'btn', disabled: true }, 'Stopping...'), force]
        : [button(state === 'failed' ? 'Start again' : 'Start', 'start', () => power('start')), force]));
    header.querySelector('.btn.primary')?.setAttribute('title', `Copy ${data.address}`);
    badge.hidden = !data.online;
    if (data.online) badge.textContent = `${data.online.count}/${data.online.max}`;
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
