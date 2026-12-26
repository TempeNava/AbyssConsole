import { get, post } from '../api.js';
import { h, clear, attempt, selecting, promptBox, segmented, copyText, isoDates } from '../ui.js';

const kind = (line) => /\/(ERROR|FATAL)\]|Exception/.test(line) ? 'err' : /\/WARN\]/.test(line) ? 'warn' : /<[^>]+>|\[Server\]/.test(line) ? 'chat' : '';

export function mount(el, data) {
  const name = data.name;
  const out = h('div', { class: 'console', tabIndex: 0, role: 'log', 'aria-label': 'Server log' });
  const source = h('select', { 'aria-label': 'Log to show', style: 'width:auto', onchange: () => { shownText = null; why = null; window.getSelection().removeAllRanges(); load(); } }, h('option', { value: 'live' }, 'Live log'));
  const input = h('input', { type: 'text', placeholder: 'Type a game command, for example: list', autocomplete: 'off', spellcheck: false, 'aria-label': 'Game command' });
  const history = []; let shownText = null, at = 0, timer, alive = true, sourcesLoaded = false;

  let filter = 'all', why = null;
  const FILTERS = [['all', 'All'], ['err', 'Errors'], ['warn', 'Warnings'], ['info', 'Info']];
  const match = (cls) => filter === 'all' || (filter === 'info' ? cls !== 'err' && cls !== 'warn' : cls === filter);
  const tabs = segmented('Show lines', FILTERS, filter, (v) => { filter = v; narrow(); });
  const narrow = () => { for (const row of out.children) row.hidden = !match(row.className); };
  const insight = h('details', { class: 'section insight', hidden: true });

  async function explain(lines) {
    const bad = lines.map((l, i) => [kind(l), i]).filter(([k]) => k === 'err').map(([, i]) => i);
    for (const b of tabs.children) {
      const n = lines.filter((l) => b.dataset.v === 'all' || (b.dataset.v === 'info' ? !['err', 'warn'].includes(kind(l)) : kind(l) === b.dataset.v)).length;
      b.textContent = `${FILTERS.find(([v]) => v === b.dataset.v)[1]} (${n})`;
    }
    insight.hidden = !bad.length;
    if (!bad.length) return;
    why ??= get(`/api/servers/${name}/why`).catch(() => null);
    const r = await why;
    if (!alive) return;
    clear(insight).append(h('summary', null, `What went wrong? ${bad.length} error ${bad.length === 1 ? 'line' : 'lines'}`),
      h('p', null, r ? r.hint : 'No explanation found.'),
      h('div', { class: 'row' }, h('span', { class: 'dim small' }, 'Found at'), bad.slice(-6).map((i) => h('button', { class: 'btn small', onclick: () => {
        filter = 'all'; for (const b of tabs.children) b.setAttribute('aria-pressed', String(b.dataset.v === 'all')); narrow();
        out.children[i]?.scrollIntoView({ block: 'center' });
      } }, `L${i + 1}`))));
  }

  async function load() {
    clearTimeout(timer);
    try {
      const r = await get(`/api/servers/${name}/logs?key=${encodeURIComponent(source.value)}&lines=500`);
      if (!alive) return;
      if (!sourcesLoaded || r.sources.length !== source.options.length) {
        const chosen = source.value; clear(source).append(...r.sources.map((s) => h('option', { value: s.key }, isoDates(s.label)))); source.value = chosen; sourcesLoaded = true;
      }
      if (r.text !== shownText && !selecting(out)) {
      shownText = r.text;
      const stuck = out.scrollTop + out.clientHeight >= out.scrollHeight - 30;
      const lines = r.text.split('\n');
      clear(out).append(...lines.map((l, i) => h('div', { class: kind(l) }, h('span', { class: 'ln', 'aria-hidden': 'true' }, String(i + 1)), l || ' ')));
      narrow(); explain(lines);
      if (stuck || !out.dataset.shown) out.scrollTop = out.scrollHeight;
      out.dataset.shown = '1';
      }
    } catch { /* keep the old text; the next poll tries again */ }
    if (alive && source.value === 'live') timer = setTimeout(load, 2500);
  }

  async function send() {
    const text = input.value.trim();
    if (!text) return;
    history.push(text); at = history.length; input.value = '';
    await run(text);
  }
  async function run(text) {
    const r = await attempt(() => post(`/api/servers/${name}/cmd`, { command: text }));
    if (r?.output) out.append(h('div', { class: 'chat' }, `> ${text}`), ...r.output.split('\n').map((l) => h('div', null, l)));
    out.scrollTop = out.scrollHeight;
  }
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') send();
    else if (e.key === 'ArrowUp' && at > 0) { input.value = history[--at]; e.preventDefault(); }
    else if (e.key === 'ArrowDown') { input.value = history[++at] || ''; at = Math.min(at, history.length); }
  });
  const quick = (label, command) => h('button', { class: 'btn small', onclick: () => run(command) }, label);
  const announce = h('button', { class: 'btn small', onclick: async () => {
    const text = (await promptBox('Message to players', 'Shown in the game chat', '', 'Send'))?.trim();
    if (text) await run(`say ${text}`);
  } }, 'Message players');
  const download = () => {
    const a = h('a', { href: URL.createObjectURL(new Blob([shownText || ''], { type: 'text/plain' })), download: `${name}-log.txt` });
    a.click(); URL.revokeObjectURL(a.href);
  };
  el.append(h('div', { class: 'row between', style: 'margin-bottom:10px' }, tabs, h('div', { class: 'row' }, source,
    h('button', { class: 'btn small', onclick: () => copyText(shownText || '') }, 'Copy'), h('button', { class: 'btn small', onclick: download }, 'Download'))), insight,
    h('div', { class: 'row', style: 'margin-bottom:10px' }, announce, quick('Save world', 'save-all'), quick('Set day', 'time set day'), quick('Clear weather', 'weather clear')), out,
    h('div', { class: 'cmdline' }, input, h('button', { class: 'btn primary', onclick: send }, 'Send')));
  load();
  return { dispose: () => { alive = false; clearTimeout(timer); } };
}
