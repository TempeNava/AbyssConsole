// Live CPU and memory: three numbers and a graph over the last minutes or hours.
import { get } from '../api.js';
import { h, clear, segmented, hm, clock as time, date } from '../ui.js';

const RANGES = [[60, '1m'], [300, '5m'], [1800, '30m'], [3600, '1h'], [14400, '4h']];
const svg = (tag, attrs, ...kids) => {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  el.append(...kids);
  return el;
};
const clock = (t) => time(t, true);

export function mount(el, data) {
  const name = data.name;
  let points = [], range = 300, memory = 0, alive = true, timer;
  const tile = (label) => {
    const value = h('b', null, '-'), bar = h('i'), note = h('span', { class: 'dim small' });
    return { value, bar, note, el: h('div', { class: 'section tile' }, h('span', { class: 'dim' }, label), value, h('div', { class: 'bar' }, bar), note) };
  };
  const cpu = tile('CPU usage'), ram = tile('RAM usage'), up = tile('Server uptime');
  up.el.querySelector('.bar').remove();
  const chart = h('div', { class: 'plot' }), tip = h('div', { class: 'tip', hidden: true });
  el.append(h('div', { class: 'tiles' }, cpu.el, ram.el, up.el),
    h('div', { class: 'section' }, h('div', { class: 'row between' }, h('h2', null, 'Performance graph'),
      segmented('Time range', RANGES, range, (v) => { range = v; draw(); })), chart, tip,
    h('div', { class: 'legend' }, h('span', { class: 'cpu' }, 'CPU (%), left'), h('span', { class: 'ram' }, 'Memory (MB), right'))));

  function draw() {
    const now = points.length ? Math.max(points.at(-1)[0], Date.now() / 1000 - 10) : Date.now() / 1000;
    const shown = points.filter((p) => p[0] >= now - range);
    tip.hidden = true;
    if (shown.length < 2) {
      clear(chart).append(h('div', { class: 'empty' }, data.state === 'active' || data.state === 'activating' ? 'Collecting numbers. The graph fills in within a few seconds.' : 'Start the server to see its graph.'));
      return;
    }
    const W = 800, H = 260, L = 44, R = 56, T = 8, B = 22;
    const cpuMax = Math.max(25, Math.ceil(Math.max(...shown.map((p) => p[1])) / 25) * 25);
    const ramMax = Math.max(1024, Math.ceil(Math.max(...shown.map((p) => p[2])) / 1024) * 1024);
    const x = (t) => L + (t - (now - range)) / range * (W - L - R), y = (v, max) => T + (1 - v / max) * (H - T - B);
    const root = svg('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart', role: 'img', 'aria-label': `CPU now ${shown.at(-1)[1]} percent, memory ${shown.at(-1)[2]} MB` });
    for (let i = 0; i <= 4; i++) {
      const at = y(i, 4);
      root.append(svg('line', { class: 'grid', x1: L, x2: W - R, y1: at, y2: at }),
        svg('text', { x: L - 6, y: at + 4, 'text-anchor': 'end' }, `${Math.round(cpuMax * i / 4)}%`),
        svg('text', { x: W - R + 6, y: at + 4 }, `${Math.round(ramMax * i / 4)}`),
        svg('text', { x: x(now - range + range * i / 4), y: H - 6, 'text-anchor': i === 0 ? 'start' : i === 4 ? 'end' : 'middle' }, clock(now - range + range * i / 4)));
    }
    // a gap in the samples means the server was off: break the line there
    const runs = [];
    for (const p of shown) (runs.length && p[0] - runs.at(-1).at(-1)[0] <= 20 ? runs.at(-1) : runs[runs.push([]) - 1]).push(p);
    for (const [cls, i, max] of [['cpu', 1, cpuMax], ['ram', 2, ramMax]]) {
      for (const run of runs) {
        const line = run.map((p) => `${x(p[0]).toFixed(1)},${y(p[i], max).toFixed(1)}`).join(' ');
        root.append(svg('polygon', { class: `area ${cls}`, points: `${x(run[0][0]).toFixed(1)},${y(0, max)} ${line} ${x(run.at(-1)[0]).toFixed(1)},${y(0, max)}` }),
          svg('polyline', { class: `series ${cls}`, points: line }));
      }
    }
    const rule = svg('line', { class: 'rule', y1: T, y2: H - B, visibility: 'hidden' });
    root.append(rule);
    root.addEventListener('pointermove', (e) => {
      const box = root.getBoundingClientRect(), t = now - range + ((e.clientX - box.left) / box.width * W - L) / (W - L - R) * range;
      const p = shown.reduce((a, b) => Math.abs(b[0] - t) < Math.abs(a[0] - t) ? b : a);
      rule.setAttribute('x1', x(p[0])); rule.setAttribute('x2', x(p[0])); rule.setAttribute('visibility', 'visible');
      tip.hidden = false;
      clear(tip).append(h('b', null, `${date(p[0])} ${clock(p[0])}`), ` CPU ${p[1]}% · Memory ${p[2].toLocaleString()} MB`);
    });
    root.addEventListener('pointerleave', () => { rule.setAttribute('visibility', 'hidden'); tip.hidden = true; });
    clear(chart).append(root);
  }

  async function load() {
    try {
      const d = await get(`/api/servers/${name}/perf?since=${points.at(-1)?.[0] || 0}`);
      if (!alive) return;
      data.state = d.state;
      points = [...points, ...d.points].slice(-2880);
      memory = parseFloat(d.memory) * (/g/i.test(d.memory) ? 1024 : 1) || 0;
      const last = d.uptime != null && points.length ? points.at(-1) : null;
      cpu.value.textContent = last ? `${last[1]}%` : '-';
      cpu.bar.style.width = `${Math.min(100, last?.[1] || 0)}%`;
      cpu.note.textContent = 'of the whole laptop';
      ram.value.textContent = last ? `${last[2].toLocaleString()} MB` : '-';
      ram.bar.style.width = `${last && memory ? Math.min(100, last[2] / memory * 100) : 0}%`;
      ram.note.textContent = memory ? `${d.memory} is set for the game, plus Java's own needs` : '';
      up.value.textContent = d.uptime != null ? hm(d.uptime) : '-';
      up.note.textContent = d.uptime != null ? 'Online' : 'Stopped';
      draw();
    } catch { /* the next poll tries again */ }
    if (alive) timer = setTimeout(load, 5000);
  }
  load();
  return { dispose: () => { alive = false; clearTimeout(timer); } };
}
