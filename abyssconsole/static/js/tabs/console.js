import { get, post } from '../api.js';
import { h, clear, attempt, selecting, promptBox } from '../ui.js';

const kind = (line) => /\/(ERROR|FATAL)\]|Exception/.test(line) ? 'err' : /\/WARN\]/.test(line) ? 'warn' : /<[^>]+>|\[Server\]/.test(line) ? 'chat' : '';

export function mount(el, data) {
  const name = data.name;
  const out = h('div', { class: 'console', tabIndex: 0, role: 'log', 'aria-label': 'Server log' });
  const source = h('select', { 'aria-label': 'Log to show', style: 'width:auto', onchange: () => { shownText = null; window.getSelection().removeAllRanges(); load(); } }, h('option', { value: 'live' }, 'Live log'));
  const input = h('input', { type: 'text', placeholder: 'Type a game command, for example: list', autocomplete: 'off', spellcheck: false, 'aria-label': 'Game command' });
  const history = []; let shownText = null, at = 0, timer, alive = true, sourcesLoaded = false;

  async function load() {
    clearTimeout(timer);
    try {
      const r = await get(`/api/servers/${name}/logs?key=${encodeURIComponent(source.value)}&lines=500`);
      if (!alive) return;
      if (!sourcesLoaded || r.sources.length !== source.options.length) {
        const chosen = source.value; clear(source).append(...r.sources.map((s) => h('option', { value: s.key }, s.label))); source.value = chosen; sourcesLoaded = true;
      }
      if (r.text !== shownText && !selecting(out)) {
      shownText = r.text;
      const stuck = out.scrollTop + out.clientHeight >= out.scrollHeight - 30;
      clear(out).append(...r.text.split('\n').map((l) => h('div', { class: kind(l) }, l || ' ')));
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
  el.append(h('div', { class: 'row', style: 'margin-bottom:10px' }, source, announce, quick('Save world', 'save-all'), quick('Set day', 'time set day'), quick('Clear weather', 'weather clear')), out,
    h('div', { class: 'cmdline' }, input, h('button', { class: 'btn primary', onclick: send }, 'Send')));
  load();
  return { dispose: () => { alive = false; clearTimeout(timer); } };
}
