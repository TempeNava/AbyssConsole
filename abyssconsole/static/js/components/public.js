// The page visitors see: only what the owner ticked in Settings.
import { get, post } from '../api.js';
import { h, clear, hm, duration, attempt, copyText, selecting, confirmBox, loaderName, loaderGlyph, STATE_TEXT } from '../ui.js';
import * as statistics from '../tabs/statistics.js';

export const hue = (text) => [...text].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 360, 7);
const face = (name) => h('span', { class: 'face', 'aria-hidden': 'true', style: `background:hsl(${hue(name)} 30% 70%)` }, name.replace(/^_+/, '').charAt(0).toUpperCase());

export function mountPublic(box) {
  const cards = new Map(); // name -> its parts, kept so that a refresh does not close what the visitor opened
  let timer, alive = true;

  function card(name) {
    const body = h('div'), mods = h('details'), stats = h('div', { class: 'pub-stats', hidden: true });
    const toggle = h('button', { class: 'btn', style: 'margin-top:24px', hidden: true, 'aria-expanded': 'false', onclick: () => {
      stats.hidden = !stats.hidden;
      toggle.setAttribute('aria-expanded', String(!stats.hidden));
      toggle.textContent = stats.hidden ? 'Show full statistics' : 'Hide statistics';
      if (!stats.hidden && !stats.firstChild) parts.dispose = statistics.mount(stats, { name, statsUrl: `/api/public/statistics?name=${encodeURIComponent(name)}` }).dispose;
    } }, 'Show full statistics');
    const parts = { el: h('section', { class: 'vessel' }, body, mods, toggle, stats), body, mods, toggle, dispose: null };
    return parts;
  }

  const press = (s, action, label, ask) => h('button', { class: `btn ${action === 'start' ? 'primary' : action === 'stop' ? 'danger' : ''}`, onclick: async (e) => {
    if (ask && !await confirmBox(`${label}?`, ask, label)) return;
    e.target.disabled = true;
    await attempt(() => post('/api/public/action', { name: s.name, action }), action === 'start' ? 'Starting. This takes a few minutes.' : 'Done');
    setTimeout(load, 4000);
  } }, label);

  function fill(parts, s) {
    const column = (title, ...kids) => h('div', null, h('h3', null, title), ...kids);
    const most = Math.max(1, ...(s.playtime || []).map((p) => p[1]));
    const buttons = [s.can_start && press(s, 'start', 'Start the server'),
      s.can_restart && press(s, 'restart', 'Restart', 'Only works while nobody is playing.'),
      s.can_stop && press(s, 'stop', 'Stop', 'The server goes offline.')].filter(Boolean);
    clear(parts.body).append(
      h('div', { class: 'pub-head' }, s.kind && h('div', { class: 'icon-box' }, s.icon ? h('img', { src: s.icon, alt: '' }) : loaderGlyph(s.kind)),
        h('div', { class: 'grow' }, h('h2', null, s.name, s.state && h('span', { class: `pill ${s.state}` }, STATE_TEXT[s.state] || s.state)),
          h('div', { class: 'dim' }, [s.kind && loaderName(s.kind), s.version, s.perf?.uptime != null && `up ${duration(s.perf.uptime)}`,
            s.perf?.tps != null && `${s.perf.tps.toFixed(1)} TPS`].filter(Boolean).join(' · ')))),
      s.address && h('div', { class: 'address' }, h('code', null, s.address), h('button', { class: 'btn primary', onclick: () => copyText(s.address) }, 'Copy address')),
      (buttons.length > 0 || s.map) && h('div', { class: 'row', style: 'margin-top:18px' }, buttons,
        s.map && h('a', { class: 'btn', href: s.map, target: '_blank', rel: 'noopener', style: 'text-decoration:none' }, 'Open the live map')),
      h('div', { class: 'columns' },
        s.note && column('Before you join', h('p', { style: 'white-space:pre-wrap' }, s.note)),
        s.players && column(`Online now (${s.players.length})`, s.players.length
          ? h('div', { class: 'chips' }, s.players.map((n) => h('span', { class: 'chip', style: 'padding-right:10px' }, face(n), n)))
          : h('p', { class: 'dim' }, 'Nobody is playing.')),
        s.playtime?.length > 0 && column('Time played', h('div', { class: 'times' }, s.playtime.map(([name, secs]) =>
          h('div', null, h('span', null, name), h('div', { class: 'bar' }, h('i', { style: `width:${secs * 100 / most}%` })), h('span', { class: 'dim' }, hm(secs))))))));
    parts.mods.hidden = !s.mods?.length;
    if (s.mods && parts.mods.dataset.count !== String(s.mods.length)) {
      parts.mods.dataset.count = s.mods.length;
      clear(parts.mods).append(h('summary', null, `${s.plugins ? 'Plugins' : 'Mods'} (${s.mods.length})`), h('div', { class: 'modlist' }, s.mods.map((m) => h('div', null, m))));
    }
    parts.toggle.hidden = !s.stats;
  }

  async function load() {
    clearTimeout(timer);
    const list = await get('/api/public').catch(() => null);
    if (!alive) return;
    if (list) {
      for (const [name, parts] of cards) if (!list.some((s) => s.name === name)) { parts.dispose?.(); parts.el.remove(); cards.delete(name); }
      for (const s of list) {
        if (!cards.has(s.name)) { cards.set(s.name, card(s.name)); box.append(cards.get(s.name).el); }
        if (!selecting(cards.get(s.name).body)) fill(cards.get(s.name), s);
      }
    }
    timer = setTimeout(() => (box.isConnected ? load() : stop()), 10000);
    return list;
  }
  function stop() { alive = false; clearTimeout(timer); for (const p of cards.values()) p.dispose?.(); }
  return { first: load(), stop };
}
