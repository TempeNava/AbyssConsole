import { get } from '../api.js';
import { h, clear, hm, num, when, isoDates } from '../ui.js';
import { barChart, lineChart } from '../components/charts.js';

const RANGES = [[1, 'Last 24 hours'], [7, 'Last 7 days'], [30, 'Last 30 days'], [0, 'Everything recorded']];
const COLUMNS = [['name', 'Player'], ['play', 'Time played'], ['deaths', 'Deaths'], ['kills', 'Mobs killed'], ['mined', 'Blocks mined'],
  ['crafted', 'Crafted'], ['walked_km', 'Travelled (km)'], ['jumps', 'Jumps'], ['advancements', 'Advancements']];

export function mount(el, data) {
  const name = data.name;
  const range = h('select', { 'aria-label': 'Time range', style: 'width:auto', onchange: load }, RANGES.map(([v, l]) => h('option', { value: v, selected: v === 7 }, l)));
  const body = h('div');
  el.append(h('div', { class: 'row', style: 'margin-bottom:18px' }, range), body);
  let sort = 'play', alive = true;

  const stat = (value, label) => h('div', { class: 'stat' }, h('b', null, value), h('span', null, label));
  const section = (title, ...kids) => h('div', { class: 'section' }, h('h2', null, title), ...kids);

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

  function world(w) {
    if (!w.players.length) return section('In the world', h('div', { class: 'empty' }, 'No player statistics yet. Minecraft writes them when players have played.'));
    const rows = [...w.players].sort((x, y) => sort === 'name' ? x.name.localeCompare(y.name) : y[sort] - x[sort]);
    const t = w.totals;
    return [
      section('In the world, all time', h('div', { class: 'stats' }, stat(hm(t.play), 'time played'), stat(num(t.mined), 'blocks mined'), stat(num(t.kills), 'mobs killed'),
        stat(num(t.deaths), 'deaths'), stat(num(Math.round(t.walked_km * 10) / 10), 'km travelled'), stat(num(t.crafted), 'items crafted'), stat(num(t.jumps), 'jumps')),
        h('div', { class: 'ledger', style: 'margin-top:14px' }, w.records.map((r) => h('div', null, h('span', null, r.label), h('span', null, `${r.name}, ${r.label.includes('time') ? hm(r.value) : num(r.value)}`))))),
      section('Leaderboard', h('p', { class: 'hint' }, 'Click a column to sort. These come from the world files, so they cover everything since the world was created. The game saves them when a player leaves and every few minutes.'),
        h('div', { style: 'overflow-x:auto' }, h('table', null, h('thead', null, h('tr', null, COLUMNS.map(([k, l]) => h('th', { class: k === 'name' ? '' : 'num' }, h('button', { class: 'sort', 'aria-sort': sort === k ? 'descending' : 'none', onclick: () => { sort = k; draw(last); } }, l, sort === k ? ' ▾' : ''))))),
          h('tbody', null, rows.map((p) => h('tr', null, COLUMNS.map(([k]) => h('td', { class: k === 'name' ? '' : 'num' }, k === 'name' ? p.name : k === 'play' ? hm(p.play) : num(p[k])))))))))];
  }

  let last = null;
  function draw(r) {
    last = r;
    const days = +range.value;
    clear(body).append(...(r.activity ? activity(r.activity, days) : data.statsUrl ? [] : [h('div', { class: 'panel' }, h('h3', null, 'Activity is not recorded yet'),
      h('p', { class: 'dim', style: 'margin-top:6px' }, r.linked ? 'Nothing has been recorded for this period. Activity is logged while the Discord watcher runs. It needs the newest version.'
        : 'Sessions, busiest hours, uptime and TPS history are recorded by the optional Discord watcher.'),
      h('a', { class: 'btn', href: '#/discord', style: 'text-decoration:none' }, 'Open the Discord page'))]), world(r.world));
  }
  async function load() {
    const r = await get(data.statsUrl ? `${data.statsUrl}&days=${range.value}` : `/api/servers/${name}/statistics?days=${range.value}`).catch(() => null);
    if (alive && r) draw(r);
  }
  load();
  return { dispose: () => { alive = false; } };
}
