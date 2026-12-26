// The "new server" wizard: type, (modpack), world, performance, review, then a progress screen.
import { get, post } from '../api.js';
import { h, clear, bytes, attempt, toast, num } from '../ui.js';
import { picker } from '../components/picker.js';

const TYPES = [
  // id, name, what it is, performance out of 5, plugins, mods, badge
  ['vanilla', 'Vanilla', 'The unmodified, official Minecraft, as Mojang makes it.', 3, false, false],
  ['paper', 'Paper', 'A faster server that runs plugins. Players join with a normal game.', 5, true, false, 'Good for plugins'],
  ['modpack', 'Modpack', 'A ready set of mods. Find one on Modrinth or CurseForge, or upload your own server zip.', 3, false, true],
  ['fabric', 'Fabric', 'A light mod loader that updates quickly. You add the mods.', 4, false, true],
  ['forge', 'Forge', 'The classic loader for big content mods. You add the mods.', 3, false, true],
  ['neoforge', 'NeoForge', 'The newer branch of Forge, for recent Minecraft versions.', 3, false, true],
];
const NAME = /^[a-z0-9][a-z0-9_-]{0,39}$/;

// Which Java a Minecraft version needs (same rule as the panel).
const javaFor = (v) => {
  const [major, minor = 0, patch = 0] = v.split('.').map(Number);
  return major > 1 ? '25' : minor > 20 || (minor === 20 && patch >= 5) ? '21' : minor >= 17 ? '17' : '8';
};

const select = (label, options, value) => h('select', { 'aria-label': label }, options.map(([v, text]) => h('option', { value: v, selected: v === value }, text)));
const field = (label, control, hint) => h('label', { class: 'field' }, h('span', null, label), control, hint && h('span', { class: 'hint' }, hint));
function toggle(label, hint, checked) {
  const input = h('input', { type: 'checkbox', checked });
  return { input, el: h('label', { class: 'service' }, h('span', null, h('b', null, label), h('span', { class: 'hint' }, hint)), input) };
}
// A two-way switch between panes, like tabs.
function segmented(entries, onPick) {
  const buttons = entries.map(([id, label, pane], i) => h('button', { type: 'button', 'aria-pressed': String(i === 0), onclick: () => show(id) }, label));
  const show = (id) => entries.forEach(([other, , pane], i) => { buttons[i].setAttribute('aria-pressed', String(other === id)); pane.hidden = other !== id; if (other === id) onPick?.(id); });
  entries.forEach(([, , pane], i) => { pane.hidden = i !== 0; });
  return h('div', { class: 'segmented', role: 'group' }, buttons);
}

export function mount(el, ctx, preset) {
  let type = TYPES.some(([id]) => id === preset) ? preset : 'vanilla';
  let pack = null, upload = false, step = 0, alive = true, timer;

  // ---------- 1: server type ----------
  const cards = TYPES.map(([id, label, text, speed, plugins, mods, badge]) => h('button', { type: 'button', class: 'type', 'data-type': id, onclick: () => choose(id) },
    h('span', { class: `glyph ${id}`, 'aria-hidden': 'true' }), h('b', null, label), h('span', { class: 'what' }, text),
    badge && h('span', { class: 'badge' }, badge),
    h('span', { class: 'meter', role: 'img', 'aria-label': `Performance ${speed} out of 5` }, [1, 2, 3, 4, 5].map((n) => h('i', { class: n <= speed ? 'on' : null }))),
    h('span', { class: 'supports' }, h('span', { class: plugins ? 'yes' : null }, plugins ? '✓ Plugins' : '✗ No plugins'), h('span', { class: mods ? 'yes' : null }, mods ? '✓ Mods' : '✗ No mods'))));
  const track = h('div', { class: 'carousel' }, cards);
  const dots = h('div', { class: 'dots' }, TYPES.map(([id, label]) => h('button', { type: 'button', 'aria-label': label, onclick: () => choose(id) })));
  const move = (by) => { const i = TYPES.findIndex(([id]) => id === type); choose(TYPES[(i + by + TYPES.length) % TYPES.length][0]); };
  function choose(id, smooth = true) {
    type = id;
    cards.forEach((c, i) => { const on = TYPES[i][0] === id; c.setAttribute('aria-pressed', String(on)); dots.children[i].setAttribute('aria-current', String(on)); });
    const card = cards[TYPES.findIndex(([t]) => t === id)];
    track.scrollTo({ left: card.offsetLeft - (track.clientWidth - card.clientWidth) / 2, behavior: smooth ? 'smooth' : 'auto' });
    extraTitle.textContent = id === 'paper' ? 'Add extra plugins' : 'Add extra mods';
    extraLabel.textContent = id === 'paper' ? 'Plugin files (.jar)' : 'Mod files (.jar)';
    drawSteps();
  }
  const typePane = h('div', null,
    h('div', { class: 'carousel-wrap', onkeydown: (e) => { if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); move(e.key === 'ArrowLeft' ? -1 : 1); cards.find((c) => c.getAttribute('aria-pressed') === 'true').focus({ preventScroll: true }); } } },
      h('button', { type: 'button', class: 'arrow left', 'aria-label': 'Previous type', onclick: () => move(-1) }, '‹'), track,
      h('button', { type: 'button', class: 'arrow right', 'aria-label': 'Next type', onclick: () => move(1) }, '›')), dots);

  // ---------- 2: modpack ----------
  const search = h('input', { type: 'text', placeholder: 'Search modpacks...', 'aria-label': 'Search modpacks' });
  const source = select('Where to search', [['modrinth', 'Modrinth'], ['curseforge', 'CurseForge']]);
  const filterVersion = select('Minecraft version', [['', 'Any version']]);
  const filterLoader = select('Mod loader', [['', 'Any loader'], ['forge', 'Forge'], ['neoforge', 'NeoForge'], ['fabric', 'Fabric']]);
  const results = h('div', { class: 'packs' });
  const cfKey = h('input', { type: 'password', placeholder: 'Paste your CurseForge API key', autocomplete: 'off', 'aria-label': 'CurseForge API key' });
  const keyBox = h('div', { class: 'field', hidden: true }, h('span', null, 'CurseForge needs a free key from console.curseforge.com'),
    h('div', { class: 'row' }, cfKey, h('button', { type: 'button', class: 'btn', onclick: async () => {
      if (await attempt(() => post('/api/settings', { cf_key: cfKey.value }), 'Key saved')) { ctx.info.cf_key = true; find(); }
    } }, 'Save key')));
  let asked = 0, typing;
  async function find() {
    const mine = ++asked;
    pack = null; drawSteps();
    keyBox.hidden = source.value !== 'curseforge' || Boolean(ctx.info.cf_key);
    if (!keyBox.hidden) { clear(results); return; }
    clear(results).append(h('div', { class: 'empty' }, 'Searching...'));
    let found;
    try { found = (await get(`/api/packs?source=${source.value}&q=${encodeURIComponent(search.value)}&version=${filterVersion.value}&loader=${filterLoader.value}`)).packs; }
    catch (e) { if (mine === asked) clear(results).append(h('div', { class: 'empty' }, e.message)); return; }
    if (mine !== asked || !alive) return;
    clear(results).append(...(found.length ? found.map((p) => {
      const card = h('button', { type: 'button', class: 'pack', 'aria-pressed': 'false', onclick: () => {
        pack = { ...p, source: source.value };
        results.querySelectorAll('.pack').forEach((c) => c.setAttribute('aria-pressed', String(c === card)));
        drawSteps();
      } },
      p.icon ? h('img', { src: p.icon, alt: '', loading: 'lazy' }) : h('span', { class: 'glyph modpack' }),
      h('span', null, h('b', null, p.title), h('span', { class: 'what' }, p.text),
        h('span', { class: 'hint' }, `${num(p.downloads)} downloads${p.author ? ` by ${p.author}` : ''}`),
        h('span', { class: 'tags' }, p.versions.slice(0, 2).map((v) => h('i', null, v)), p.loaders.map((l) => h('i', { class: 'loader' }, l)))));
      return card;
    }) : [h('div', { class: 'empty' }, 'No modpack matches. Try another word or version.')]));
  }
  search.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(find, 400); });
  for (const s of [source, filterVersion, filterLoader]) s.addEventListener('change', find);
  const zip = picker({ kind: 'zip' });
  const browsePane = h('div', { class: 'stack' }, search, h('div', { class: 'row filters' }, source, filterVersion, filterLoader), keyBox, results);
  const uploadPane = h('div', { class: 'field' }, h('span', null, 'A server pack zip (Forge)'), zip.el);
  const packPane = h('div', { class: 'stack' }, segmented([['browse', 'Browse modpacks', browsePane], ['upload', 'Upload a zip', uploadPane]],
    (id) => { upload = id === 'upload'; drawSteps(); }), browsePane, uploadPane);

  // ---------- 3: world ----------
  const versionList = select('Minecraft version', []);
  const versionText = h('input', { type: 'text', placeholder: '1.21.1', 'aria-label': 'Minecraft version', hidden: true }); // only when Mojang's list cannot be fetched
  const versionBox = h('div', { class: 'field' }, h('span', null, 'Minecraft version'), versionList, versionText);
  const packVersion = select('Minecraft version of the pack', []);
  const packVersionBox = field('Minecraft version', packVersion);
  const fileId = h('input', { type: 'text', placeholder: 'Newest' });
  const fileBox = field('Pack file id (optional)', fileId);
  const seed = h('input', { type: 'text', placeholder: 'Leave blank for a random seed', maxLength: 64 });
  const levelType = select('World type', [['', 'Default'], ['flat', 'Flat'], ['large_biomes', 'Large biomes'], ['amplified', 'Amplified']]);
  const gamemode = select('Default game mode', [['', 'Normal (survival)'], ['creative', 'Creative'], ['adventure', 'Adventure'], ['spectator', 'Spectator']]);
  const java = select('Java', [['8', 'Java 8'], ['17', 'Java 17'], ['21', 'Java 21'], ['25', 'Java 25']], '17');
  const javaBox = field('Java', java, 'Picked for you from the Minecraft version. A zip pack sets its own.');
  packVersion.addEventListener('change', () => { java.value = javaFor(packVersion.value); });
  const world = picker({ kind: 'world' }), mods = picker({ kind: 'mod', multiple: true });
  const extraTitle = h('summary', null, 'Add extra mods'), extraLabel = h('span', null, 'Mod files (.jar)');
  const newWorld = h('div', { class: 'stack' }, field('World seed (optional)', seed), field('World type', levelType));
  const oldWorld = h('div', { class: 'field' }, h('span', null, 'Your world as .tar.gz, with a "world" folder inside'), world.el);
  let importing = false;
  const worldPane = h('div', { class: 'stack' },
    segmented([['new', 'Create new world', newWorld], ['import', 'Import existing world', oldWorld]], (id) => { importing = id === 'import'; }),
    versionBox, packVersionBox, fileBox, newWorld, oldWorld, field('Default game mode', gamemode), javaBox,
    h('details', null, extraTitle, h('div', { class: 'field', style: 'margin-top:12px' }, extraLabel, mods.el)));

  // ---------- 4: performance ----------
  const name = h('input', { type: 'text', placeholder: 'my-server', autocomplete: 'off', maxLength: 40, oninput: drawSteps });
  const memory = h('input', { type: 'range', min: 1, max: 16, value: 8, 'aria-label': 'Memory in GB' });
  const memoryText = h('b'), memoryNote = h('div', { class: 'note', hidden: true, role: 'status' }), memoryScale = h('div', { class: 'row scale hint' });
  let available = null;
  function drawMemory() {
    memoryText.textContent = `${memory.value} GB`;
    const over = available !== null && +memory.value > available;
    memoryNote.hidden = !over;
    memoryNote.textContent = over ? `That is more than the ${available.toFixed(1)} GB free right now. The laptop will slow down unless you close other programs.` : '';
  }
  memory.addEventListener('input', drawMemory);
  const port = h('input', { type: 'number', min: 1024, max: 65535, placeholder: '25565' });
  const bluemap = toggle('BlueMap', 'A live web map. Downloads textures from Mojang.', true), voice = toggle('Simple Voice Chat', 'Talk in game. Players need the mod too.', true),
    chunky = toggle('Chunky', 'Creates the world ahead of time to cut lag.', true), nightly = toggle('Nightly backup', 'Backs up and restarts every night.', true),
    boot = toggle('Start on boot', 'Starts with the laptop. Only one server can.', false);
  const time = h('input', { type: 'text', value: '05:00', pattern: '([01]\\d|2[0-3]):[0-5]\\d', style: 'width:100px' });
  const perfPane = h('div', { class: 'stack' },
    field('Name your server', name, 'Small letters, digits, - and _.'),
    h('div', { class: 'field' }, h('span', null, 'Memory ', memoryText), memory, memoryScale, memoryNote),
    h('div', { class: 'grid2' }, field('Game port', port), field('Nightly restart at', time)),
    h('div', { class: 'services' }, bluemap.el, voice.el, chunky.el, nightly.el, boot.el));

  // ---------- 5: review ----------
  const summary = h('dl', { class: 'summary' });
  const eula = h('input', { type: 'checkbox', onchange: drawSteps });
  const reviewPane = h('div', { class: 'stack' }, summary,
    h('label', { class: 'check' }, eula, h('span', null, 'I accept the ', h('a', { href: 'https://www.minecraft.net/eula', target: '_blank', rel: 'noreferrer' }, 'Minecraft EULA'))));

  const mode = () => (type !== 'modpack' ? type : upload ? 'zip' : pack?.source || 'modrinth');
  const plain = () => type !== 'modpack';
  const version = () => (versionText.hidden ? versionList.value : versionText.value.trim());

  function drawSummary() {
    const extras = type === 'vanilla' ? [] : [[bluemap, 'BlueMap'], [voice, 'Voice chat'], [chunky, 'Chunky']].filter(([t]) => t.input.checked).map(([, l]) => l);
    const rows = [
      ['Server type', TYPES.find(([id]) => id === type)[1]], ['Name', name.value.trim()],
      type === 'modpack' && ['Modpack', upload ? zip.value() : pack?.title],
      ['Minecraft', plain() ? version() : upload ? 'From the zip' : mode() === 'modrinth' ? packVersion.value : 'Newest file of the pack'],
      ['Memory', `${memory.value} GB`], ['World', importing ? `Imported from ${world.value() || '(nothing picked)'}` : seed.value ? `New, seed ${seed.value}` : 'New, random seed'],
      ['Extras', extras.join(', ') || 'None'], ['Nightly backup', nightly.input.checked ? `At ${time.value}` : 'Off'],
    ];
    clear(summary).append(...rows.filter(Boolean).map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v || '-'))));
  }

  // ---------- the frame ----------
  const STEPS = [['type', 'Server type', 'Server type', 'Pick what kind of Minecraft server you want to run.', typePane],
    ['pack', 'Modpack', 'Choose a modpack', 'Search Modrinth or CurseForge, or upload your own.', packPane],
    ['world', 'World', 'World setup', 'Set up the world and the game version.', worldPane],
    ['perf', 'Performance', 'Performance setup', 'Name your server and decide how much of the laptop it gets.', perfPane],
    ['review', 'Review', 'Review your setup', 'Check everything before the server is created.', reviewPane]];
  const shown = () => STEPS.filter(([id]) => id !== 'pack' || type === 'modpack');
  const stepper = h('ol', { class: 'stepper' }), title = h('h2'), subtitle = h('p', { class: 'dim' });
  const back = h('button', { type: 'button', class: 'btn', onclick: () => go(step - 1) }, 'Back');
  const next = h('button', { type: 'button', class: 'btn primary', onclick: () => go(step + 1) }, 'Next');
  const launch = h('button', { type: 'button', class: 'btn primary launch', onclick: create }, 'Launch server');
  const body = h('div', { class: 'wizard-body' }, h('div', { class: 'wizard-title' }, title, subtitle), STEPS.map((s) => s[4]));
  const wizard = h('div', { class: 'wizard' }, stepper, body, h('div', { class: 'wizard-foot' }, back, h('span'), next, launch));

  // Why the current step cannot be left yet, or null.
  function missing(id) {
    if (id === 'pack' && !(upload ? zip.value() : pack)) return upload ? 'Pick or upload a zip first.' : 'Pick a modpack first.';
    if (id === 'world' && plain() && !/^\d+\.\d+(\.\d+)?$/.test(version())) return 'Choose a Minecraft version.';
    if (id === 'world' && importing && !world.value()) return 'Pick the world file, or choose "Create new world".';
    if (id === 'perf' && !NAME.test(name.value.trim())) return 'Give the server a name: small letters, digits, - or _.';
    return null;
  }
  function drawSteps() {
    const list = shown();
    step = Math.min(step, list.length - 1);
    clear(stepper).append(...list.map(([, label], i) => h('li', { class: i < step ? 'done' : null, 'aria-current': i === step ? 'step' : null },
      h('button', { type: 'button', disabled: i > step, onclick: () => go(i) }, h('i', null, i + 1), h('span', null, label)))));
    const [id, , heading, text] = list[step];
    title.textContent = heading; subtitle.textContent = text;
    for (const [other, , , , pane] of STEPS) pane.hidden = other !== id;
    back.hidden = step === 0;
    next.hidden = id === 'review';
    launch.hidden = id !== 'review';
    launch.disabled = !eula.checked;
  }
  function go(to) {
    const list = shown();
    if (to > step) { const why = missing(list[step][0]); if (why) return toast(why, 'error'); }
    step = Math.max(0, Math.min(to, list.length - 1));
    const id = list[step][0];
    if (id === 'pack' && !results.childElementCount) find();
    if (id === 'world') {
      versionBox.hidden = !plain();
      const modrinth = !plain() && !upload && pack?.source === 'modrinth';
      packVersionBox.hidden = !modrinth;
      fileBox.hidden = mode() !== 'curseforge';
      javaBox.hidden = plain();
      if (modrinth && packVersion.dataset.pack !== pack.url) {
        const wanted = pack.versions.includes(filterVersion.value) ? filterVersion.value : pack.versions[0];
        clear(packVersion).append(...pack.versions.map((v) => h('option', { value: v }, v)));
        packVersion.value = wanted; packVersion.dataset.pack = pack.url;
      }
      if (!plain() && !upload && pack?.versions.length) java.value = javaFor(modrinth ? packVersion.value : pack.versions[0]);
    }
    if (id === 'perf') for (const t of [bluemap, voice, chunky]) t.el.hidden = type === 'vanilla';
    if (id === 'review') drawSummary();
    drawSteps();
    if (id === 'type') choose(type, false);
    body.scrollTop = 0;
    window.scrollTo(0, 0);
  }

  async function create() {
    launch.disabled = true;
    const m = mode(), server = name.value.trim();
    const ok = await attempt(() => post('/api/servers', {
      name: server, mode: m, file: upload ? zip.value() : '', url: type === 'modpack' && !upload ? pack.url : '',
      // plain types: the version picked. Modrinth: the Minecraft version. CurseForge: an optional file id.
      version: plain() ? version() : m === 'modrinth' ? packVersion.value : m === 'curseforge' ? fileId.value.trim() : '',
      java: java.value, memory: +memory.value, port: +port.value || 0, world: importing ? world.value() : '', mods: mods.value(),
      seed: importing ? '' : seed.value.trim(), level_type: importing ? '' : levelType.value, gamemode: gamemode.value,
      bluemap: bluemap.input.checked, voice: voice.input.checked, chunky: chunky.input.checked, nightly: nightly.input.checked, time: time.value, boot: boot.input.checked, eula: eula.checked }));
    if (!ok) { launch.disabled = false; return; }
    ctx.jobs.refresh(); ctx.refreshServers();
    progress(server);
  }

  // ---------- after "Launch" ----------
  function progress(server) {
    const mark = () => h('li', null, h('i'), h('span'));
    const steps = [mark(), mark(), mark()];
    const set = (i, state, label) => { steps[i].className = state; steps[i].lastChild.textContent = label; };
    set(0, 'now', 'Preparing server files'); set(1, '', 'Starting the Minecraft server'); set(2, '', 'Ready to join');
    const log = h('pre', { class: 'console', hidden: true, tabIndex: 0, 'aria-label': 'Setup console' });
    const show = h('button', { type: 'button', class: 'btn', onclick: () => { log.hidden = !log.hidden; show.textContent = log.hidden ? 'Show console' : 'Hide console'; log.scrollTop = log.scrollHeight; } }, 'Show console');
    const note = h('p', { class: 'dim' }, 'The first start can take many minutes. You can leave this page; it carries on.');
    clear(el).append(h('div', { class: 'wizard progress' }, h('h2', null, `Setting up ${server}`), h('ol', { class: 'progress-steps' }, steps), note,
      h('div', { class: 'row' }, show, h('a', { class: 'btn primary', href: `#/server/${server}` }, 'Open server')), log));
    async function poll() {
      const jobs = await get('/api/jobs').catch(() => []);
      const job = [...jobs].reverse().find((j) => j.title === `Create ${server}`);
      let lines = job?.log || [], done = false;
      if (job?.state === 'failed') { set(0, 'failed', 'Could not create the server'); note.textContent = lines.at(-1) || 'See the console.'; log.hidden = false; done = true; }
      else if (job?.state === 'done') {
        set(0, 'done', 'Server files prepared');
        const info = await get(`/api/servers/${server}`).catch(() => null);
        const live = await get(`/api/servers/${server}/logs?key=live&lines=200`).catch(() => null);
        if (live?.text) lines = [...lines, '', ...live.text.split('\n')];
        if (lines.some((l) => l.includes('Created, but not started'))) { set(1, '', 'Not started: another server uses the port. Press Start on its page.'); done = true; }
        else if (info?.state === 'active') { set(1, 'done', 'Minecraft server started'); set(2, 'done', 'Ready to join'); done = true; }
        else if (info?.state === 'failed') { set(1, 'failed', 'The server stopped with an error'); note.textContent = 'Open the server to see why.'; done = true; }
        else set(1, 'now', 'Starting the Minecraft server');
      }
      if (!alive) return;
      const stuck = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
      log.textContent = lines.join('\n') || 'Starting...';
      if (stuck) log.scrollTop = log.scrollHeight;
      if (!done) timer = setTimeout(poll, 2000);
    }
    poll();
  }

  el.append(wizard);
  drawSteps(); drawMemory();
  requestAnimationFrame(() => choose(type, false));

  get('/api/system').then((s) => {
    const total = Math.max(1, Math.floor(s.mem_total / 1e9));
    available = s.mem_available / 1e9;
    memory.max = total; memory.value = Math.min(8, Math.max(1, Math.floor(available)));
    clear(memoryScale).append(h('span', null, '1 GB'), h('span', null, `Free now: ${bytes(s.mem_available)}`), h('span', null, `${total} GB`));
    drawMemory();
  }).catch(() => {});
  get('/api/versions').then(({ versions }) => {
    clear(versionList).append(...versions.map((v) => h('option', { value: v }, v)));
    filterVersion.append(...versions.slice(0, 60).map((v) => h('option', { value: v }, v)));
  }).catch(() => { versionList.hidden = true; versionText.hidden = false; });

  return () => { alive = false; clearTimeout(timer); clearTimeout(typing); };
}
