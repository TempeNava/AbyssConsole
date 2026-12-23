// Small hand-made SVG charts. Colours come from CSS (see .chart in app.css), so both themes work.
const NS = 'http://www.w3.org/2000/svg';
const svg = (tag, attrs = {}, ...kids) => {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  el.append(...kids);
  return el;
};
const W = 640, PAD = { l: 38, r: 8, t: 8, b: 22 };

function frame(height, yMax, ticks, format) {
  const root = svg('svg', { viewBox: `0 0 ${W} ${height}`, class: 'chart', role: 'img' });
  for (let i = 0; i <= ticks; i++) {
    const y = PAD.t + (height - PAD.t - PAD.b) * (1 - i / ticks);
    root.append(svg('line', { x1: PAD.l, x2: W - PAD.r, y1: y, y2: y, class: 'grid' }),
      svg('text', { x: PAD.l - 6, y: y + 4, 'text-anchor': 'end' }, format(yMax * i / ticks)));
  }
  return root;
}

// values: numbers, labels: text under some bars, titles: hover text per bar, highlight: index drawn in the accent colour
export function barChart({ values, labels, titles, highlight = -1, height = 170, format = (v) => Math.round(v), every = 1, label }) {
  const max = Math.max(1, ...values), top = niceMax(max);
  const root = frame(height, top, 4, format);
  root.setAttribute('aria-label', label);
  const slot = (W - PAD.l - PAD.r) / values.length, plot = height - PAD.t - PAD.b;
  values.forEach((v, i) => {
    const h = plot * v / top;
    root.append(svg('rect', { x: PAD.l + i * slot + slot * 0.15, y: PAD.t + plot - h, width: slot * 0.7, height: h, class: i === highlight ? 'col hi' : 'col' }, svg('title', {}, titles[i])));
    if (i % every === 0) root.append(svg('text', { x: PAD.l + i * slot + slot / 2, y: height - 6, 'text-anchor': 'middle' }, labels[i]));
  });
  return root;
}

// points: [[epochSeconds, value]], value null = gap. yMax fixed (for example 20 for TPS) or automatic.
export function lineChart({ points, height = 170, yMax, format = (v) => Math.round(v), label, step = false }) {
  const real = points.filter((p) => p[1] != null);
  const top = yMax || niceMax(Math.max(1, ...real.map((p) => p[1])));
  const root = frame(height, top, 4, format);
  root.setAttribute('aria-label', label);
  if (real.length < 2) { root.append(svg('text', { x: W / 2, y: height / 2, 'text-anchor': 'middle' }, 'Not enough data yet')); return root; }
  const t0 = real[0][0], t1 = real[real.length - 1][0], plot = height - PAD.t - PAD.b;
  const x = (t) => PAD.l + (W - PAD.l - PAD.r) * (t - t0) / Math.max(1, t1 - t0);
  const y = (v) => PAD.t + plot * (1 - Math.min(v, top) / top);
  let d = '';
  real.forEach(([t, v], i) => { d += i ? (step ? `H${x(t)}V${y(v)}` : `L${x(t)} ${y(v)}`) : `M${x(t)} ${y(v)}`; });
  root.append(svg('path', { d, class: 'line' }));
  const fmt = (t) => new Date(t * 1000).toLocaleString([], t1 - t0 > 172800 ? { day: 'numeric', month: 'short' } : { hour: '2-digit', minute: '2-digit' });
  root.append(svg('text', { x: PAD.l, y: height - 6 }, fmt(t0)), svg('text', { x: W - PAD.r, y: height - 6, 'text-anchor': 'end' }, fmt(t1)));
  return root;
}

function niceMax(v) {
  const p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 4 ? 4 : n <= 5 ? 5 : 10) * p;
}
