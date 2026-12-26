import { get } from '../api.js';
import { h, clear, hm, num, when, isoDates, segmented } from '../ui.js';
import { barChart, lineChart } from '../components/charts.js';

const RANGES = [[1, 'Last 24 hours'], [7, 'Last 7 days'], [30, 'Last 30 days'], [0, 'Everything recorded']];
const COLUMNS = [['name', 'Player'], ['play', 'Time played'], ['deaths', 'Deaths'], ['kills', 'Mobs killed'], ['mined', 'Blocks mined'],
  ['crafted', 'Crafted'], ['walked_km', 'Travelled (km)'], ['jumps', 'Jumps'], ['advancements', 'Advancements']];
// every number kept per player: key, label
const NUMBERS = [...COLUMNS.slice(1), ['damage_dealt', 'Damage dealt (hearts)'], ['damage_taken', 'Damage taken (hearts)'], ['player_kills', 'Players killed'],
  ['fish', 'Fish caught'], ['bred', 'Animals bred'], ['trades', 'Villager trades'], ['slept', 'Nights slept'], ['enchants', 'Items enchanted'], ['chests', 'Chests opened']];
const KINDS = [['mined', 'Most mined'], ['killed', 'Most killed'], ['killed_by', 'What kills players'], ['crafted', 'Most crafted'], ['used', 'Most used']];
const VIEWS = [['overview', 'Overview'], ['players', 'Players'], ['ranks', 'Leaderboards'], ['activity', 'Activity']];

const value = (key, v) => key === 'play' || key === 'alive' ? hm(v) : num(Math.round(v * 10) / 10);
// "minecraft:deepslate_diamond_ore" -> "Deepslate diamond ore"; other mods keep their name in front
const thing = (id) => {
  const [mod, path = mod] = id.split(':');
  const words = path.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());
  return mod === 'minecraft' || !id.includes(':') ? words : `${words} (${mod})`;
};

export function mount(el, data) {
  const name = data.name;
  const range = h('select', { 'aria-label': 'Time range', style: 'width:auto', onchange: load }, RANGES.map(([v, l]) => h('option', { value: v, selected: v === 7 }, l)));
  const body = h('div'), bar = h('div', { class: 'row between', style: 'margin-bottom:18px' });
  el.append(bar, body);
  let sort = 'play', view = 'overview', who = null, rank = 'play', alive = true, last = null;

  const stat = (value, label) => h('div', { class: 'stat' }, h('b', null, value), h('span', null, label));
  const section = (title, ...kids) => h('div', { class: 'section' }, h('h2', null, title), ...kids);
  // a list of bars, longest first: [label, number, text, click]
  const bars = (rows) => {
    const max = Math.max(1, ...rows.map((r) => r[1]));
    return h('div', { class: 'rank' }, rows.map(([label, n, text, open]) => h('div', null,
      open ? h('button', { type: 'button', class: 'sort', onclick: open }, label) : h('span', null, label),
      h('div', { class: 'bar' }, h('i', { style: `width:${n * 100 / max}%` })), h('span', null, text))));
  };
  const tops = (top) => h('div', { class: 'rank-grid' }, KINDS.filter(([k]) => top[k].length).map(([k, title]) =>
    section(title, bars(top[k].map(([id, n]) => [thing(id), n, num(n)])))));
  const show = (player) => { who = player; view = 'players'; draw(last); };

  function activity(a, days) {
    const pct = Math.min(100, Math.round(a.uptime_seconds * 100 / a.window_seconds));
    const hours = a.hours.map((s) => Math.round(s / 60)); // minutes of play per clock hour
    const labels = a.hours.map((_, i) => String(i).padStart(2, '0'));
    const dayMap = Object.fromEntries(a.days_played);
    const shown = Math.min(days || 30, 30), dayKeys = [];
    for (let i = shown - 1; i >= 0; i--) { const d = new Date(a.now * 1000 - i * 86400000); dayKeys.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`); }
    const series = a.series || [];
    return [
      section('Activity', h('div', { class: 'stats' },
        stat(num(a.unique_players), 'players'), stat(hm(a.playtime_seconds), 'time played'), stat(num(a.sessions), 'sessions'),
        stat(hm(a.avg_session_seconds), 'average session'), stat(num(a.peak_players), 'most at once'), stat(`${pct}%`, 'time online'),
        stat(num(a.restarts), 'restarts'), stat(num(a.crashes), 'crashes'), a.avg_tps != null && stat(a.avg_tps.toFixed(1), 'average TPS'),
        a.avg_load_seconds != null && stat(hm(a.avg_load_seconds), 'average start time')),
        h('div', { class: 'ledger', style: 'margin-top:14px' },
          a.peak_time && h('div', null, h('span', null, 'Busiest moment'), h('span', null, `${a.peak_players} players, ${when(a.peak_time)}`)),
          a.busiest_hour != null && h('div', null, h('span', null, 'Busiest hour of the day'), h('span', null, `${String(a.busiest_hour).padStart(2, '0')}:00`)),
          a.busiest_day && h('div', null, h('span', null, 'Busiest day'), h('span', null, `${isoDates(a.busiest_day.date)}, ${hm(a.busiest_day.seconds)}`)),
          a.longest && h('div', null, h('span', null, 'Longest session'), h('span', null, `${a.longest.name}, ${hm(a.longest.seconds)}`)),
          a.new_players.length > 0 && h('div', null, h('span', null, 'New players'), h('span', null, a.new_players.join(', '))))),
      section('When people play', h('p', { class: 'hint' }, 'Minutes of play in each hour of the day, all players added up.'),
        barChart({ values: hours, labels, titles: hours.map((m, i) => `${labels[i]}:00, ${m} min`), highlight: a.busiest_hour ?? -1, every: 3, label: 'Play time by hour of the day', format: (v) => `${Math.round(v)}m` })),
      section('Play time per day', barChart({ values: dayKeys.map((k) => Math.round((dayMap[k] || 0) / 60)), labels: dayKeys.map((k) => k.slice(8)), titles: dayKeys.map((k) => `${isoDates(k)}, ${hm(dayMap[k] || 0)}`),
        every: shown > 14 ? 3 : 1, label: 'Play time per day', format: (v) => `${Math.round(v)}m` })),
      section('Players online', lineChart({ points: series.map((p) => [p[0], p[1]]), step: true, label: 'Players online over time' })),
      series.some((p) => p[2] != null) && section('Server speed', h('p', { class: 'hint' }, '20 is perfect. Below 20 the game runs slower than real time.'),
        lineChart({ points: series.map((p) => [p[0], p[2]]), yMax: 20, label: 'TPS over time' })),
      a.top.length > 0 && section('Who played most', h('table', null, h('thead', null, h('tr', null, h('th', null, 'Player'), h('th', { class: 'num' }, 'Time played'), h('th', { class: 'num' }, 'Sessions'), h('th', { style: 'width:35%' }))),
        h('tbody', null, a.top.slice(0, 15).map((t) => h('tr', null, h('td', null, t.name), h('td', { class: 'num' }, hm(t.seconds)), h('td', { class: 'num' }, num(t.sessions)),
          h('td', null, h('div', { class: 'bar' }, h('i', { style: `width:${t.seconds * 100 / a.top[0].seconds}%` }))))))))];
  }

  function overview(w) {
    const t = w.totals;
    return [
      section('Everyone together, all time', h('div', { class: 'stats' }, stat(num(w.players.length), 'players'), stat(hm(t.play), 'time played'), stat(num(t.mined), 'blocks mined'),
        stat(num(t.kills), 'mobs killed'), stat(num(t.deaths), 'deaths'), stat(value('walked_km', t.walked_km), 'km travelled'), stat(num(t.crafted), 'items crafted'),
        stat(num(t.damage_dealt), 'hearts of damage dealt'), stat(num(t.fish), 'fish caught'), stat(num(t.bred), 'animals bred'), stat(num(t.trades), 'villager trades'), stat(num(t.slept), 'nights slept'))),
      w.records.length > 0 && section('Records', h('p', { class: 'hint' }, 'Press a name to see that player.'),
        h('div', { class: 'ledger' }, w.records.map((r) => h('div', null, h('span', null, r.label),
          h('span', null, h('button', { type: 'button', class: 'sort', onclick: () => show(r.name) }, r.name), `, ${r.label.includes('time') ? hm(r.value) : value('', r.value)}`))))),
      tops(w.top)];
  }

  function player(w) {
    const p = w.players.find((x) => x.name === who) || w.players[0];
    who = p.name;
    const km = Object.entries(p.travel).filter(([, v]) => v > 0);
    return [
      h('div', { class: 'row', style: 'margin-bottom:18px', role: 'group', 'aria-label': 'Player' }, w.players.map((x) =>
        h('button', { type: 'button', class: `btn${x.name === who ? ' primary' : ''}`, 'aria-pressed': String(x.name === who), onclick: () => show(x.name) }, x.name))),
      section(p.name, h('p', { class: 'hint' }, `Last saved ${when(p.saved)}. Alive for ${hm(p.alive)} since the last death.`),
        h('div', { class: 'stats' }, NUMBERS.map(([k, l]) => stat(value(k, p[k]), l.toLowerCase())))),
      km.length > 0 && section('How they travel', bars(km.sort((a, b) => b[1] - a[1]).map(([label, n]) => [label, n, `${value('', n)} km`]))),
      tops(p.top)];
  }

  function ranks(w) {
    const pick = h('select', { 'aria-label': 'Rank players by', style: 'width:auto', onchange: () => { rank = pick.value; draw(last); } }, NUMBERS.map(([k, l]) => h('option', { value: k, selected: k === rank }, l)));
    const rows = [...w.players].sort((x, y) => sort === 'name' ? x.name.localeCompare(y.name) : y[sort] - x[sort]);
    return [
      section('Ranking', h('div', { style: 'margin-bottom:14px' }, pick),
        bars([...w.players].sort((x, y) => y[rank] - x[rank]).map((p, i) => [`${i + 1}. ${p.name}`, p[rank], value(rank, p[rank]), () => show(p.name)]))),
      section('Side by side', h('p', { class: 'hint' }, 'Press a column to sort, or a name to see that player.'),
        h('div', { style: 'overflow-x:auto' }, h('table', null, h('thead', null, h('tr', null, COLUMNS.map(([k, l]) => h('th', { class: k === 'name' ? '' : 'num' }, h('button', { class: 'sort', 'aria-sort': sort === k ? 'descending' : 'none', onclick: () => { sort = k; draw(last); } }, l, sort === k ? ' ▾' : ''))))),
          h('tbody', null, rows.map((p) => h('tr', null, COLUMNS.map(([k]) => h('td', { class: k === 'name' ? '' : 'num' },
            k === 'name' ? h('button', { type: 'button', class: 'sort', onclick: () => show(p.name) }, p.name) : value(k, p[k])))))))))];
  }

  const missing = (linked) => h('div', { class: 'section' }, h('h3', null, 'Activity is not recorded yet'),
    h('p', { class: 'dim', style: 'margin-top:6px' }, linked ? 'Nothing has been recorded for this period. Activity is logged while the Discord watcher runs. It needs the newest version.'
      : 'Sessions, busiest hours, uptime and TPS history are recorded by the optional Discord watcher.'),
    h('a', { class: 'btn', href: '#/discord', style: 'text-decoration:none' }, 'Open the Discord page'));

  function draw(r) {
    last = r;
    const w = r.world, visitor = Boolean(data.statsUrl);
    // visitors are not shown a tab about a feature they cannot turn on
    const views = VIEWS.filter(([v]) => v !== 'activity' || r.activity || !visitor);
    if (!views.some(([v]) => v === view)) view = 'overview';
    if (!bar.contains(document.activeElement)) {
      clear(bar).append(segmented('Statistics pages', views, view, (v) => { view = v; draw(last); }), range);
    } else for (const b of bar.querySelectorAll('.seg button')) b.setAttribute('aria-pressed', String(b.dataset.v === view));
    range.hidden = view !== 'activity';
    const none = () => [section('In the world', h('div', { class: 'empty' }, 'No player statistics yet. Minecraft writes them when players have played.'))];
    const page = view === 'activity' ? (r.activity ? activity(r.activity, +range.value) : [missing(r.linked)])
      : !w.players.length ? none() : { overview, players: player, ranks }[view](w);
    clear(body).append(...page.filter(Boolean));
  }
  async function load() {
    const r = await get(data.statsUrl ? `${data.statsUrl}&days=${range.value}` : `/api/servers/${name}/statistics?days=${range.value}`).catch(() => null);
    if (alive && r) draw(r);
  }
  load();
  return { dispose: () => { alive = false; } };
}
