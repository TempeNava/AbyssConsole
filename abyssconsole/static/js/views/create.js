import { get, post } from '../api.js';
import { h, attempt } from '../ui.js';
import { picker } from '../components/picker.js';

export function mount(el, ctx) {
  const name = h('input', { type: 'text', placeholder: 'my-pack', autocomplete: 'off', pattern: '[a-z0-9][a-z0-9_\\-]*' });
  const sources = { zip: 'A server zip', curseforge: 'CurseForge modpack', modrinth: 'Modrinth modpack', vanilla: 'Vanilla', paper: 'Paper (plugins)', fabric: 'Fabric', forge: 'Forge', neoforge: 'NeoForge' };
  const plain = ['vanilla', 'paper', 'fabric', 'forge', 'neoforge'];
  const mcVersion = h('input', { type: 'text', placeholder: '1.21.1' });
  const versionBox = h('label', { class: 'field' }, h('span', null, 'Minecraft version'), mcVersion);
  const radios = Object.entries(sources).map(([id, label]) => h('label', { class: 'check' }, h('input', { type: 'radio', name: 'source', value: id, checked: id === 'zip', onchange: show }), h('span', null, label)));
  const zip = picker({ kind: 'zip' });
  const url = h('input', { type: 'text', placeholder: 'https://www.curseforge.com/minecraft/modpacks/...' });
  const version = h('input', { type: 'text', placeholder: 'Newest' });
  const cfKey = h('input', { type: 'password', placeholder: 'Paste your CurseForge API key', autocomplete: 'off' });
  const memory = h('input', { type: 'number', min: 1, max: 64, value: 9 });
  const port = h('input', { type: 'number', min: 1024, max: 65535, placeholder: '25565' });
  const java = h('select', null, ['17', '21', '8'].map((v) => h('option', { value: v }, `Java ${v}`)));
  const world = picker({ kind: 'world' });
  const mods = picker({ kind: 'mod', multiple: true });
  const time = h('input', { type: 'text', value: '05:00', pattern: '([01]\\d|2[0-3]):[0-5]\\d', style: 'width:90px' });
  const toggle = (label, checked, hint) => { const input = h('input', { type: 'checkbox', checked }); return { input, el: h('label', { class: 'check' }, input, h('span', null, label, hint && h('span', { class: 'hint', style: 'display:block' }, hint))) }; };
  const bluemap = toggle('BlueMap live web map', true, 'Downloads Minecraft textures from Mojang'), voice = toggle('Simple Voice Chat', true), chunky = toggle('Chunky (pre-generate the world)', true), boot = toggle('Start when the laptop boots', false);
  const nightly = toggle('Nightly backup and restart', true);
  const eula = toggle('I accept the Minecraft EULA', false, 'minecraft.net/eula');

  const zipBox = h('div', { class: 'field' }, h('span', null, 'Server zip'), zip.el);
  const linkBox = h('div', { class: 'stack' }, h('label', { class: 'field' }, h('span', null, 'Pack link or name'), url),
    h('label', { class: 'field' }, h('span', null, 'Version or file id (optional)'), version));
  const keyBox = h('label', { class: 'field' }, h('span', null, 'CurseForge API key'), cfKey, h('span', { class: 'hint' }, 'Free at console.curseforge.com. Saved on this laptop for next time.'));
  const javaBox = h('label', { class: 'field' }, h('span', null, 'Java (21 for Minecraft 1.20.5 and newer)'), java);
  function show() {
    const mode = el.querySelector('input[name=source]:checked').value;
    zipBox.hidden = mode !== 'zip';
    linkBox.hidden = mode === 'zip' || plain.includes(mode); versionBox.hidden = !plain.includes(mode); javaBox.hidden = plain.includes(mode);
    for (const t of [bluemap, voice, chunky]) t.el.hidden = mode === 'vanilla';
    keyBox.hidden = mode !== 'curseforge' || ctx.info.cf_key;
    url.placeholder = mode === 'curseforge' ? 'https://www.curseforge.com/minecraft/modpacks/...' : 'https://modrinth.com/modpack/... or its name';
  }

  const submit = h('button', { class: 'btn primary', type: 'submit' }, 'Create server');
  const form = h('form', { class: 'stack', style: 'max-width:640px', onsubmit: async (e) => {
    e.preventDefault();
    const mode = el.querySelector('input[name=source]:checked').value;
    submit.disabled = true;
    const ok = await attempt(() => post('/api/servers', { name: name.value.trim(), mode, file: zip.value(), url: url.value, version: plain.includes(mode) ? mcVersion.value.trim() : version.value,
      cf_key: cfKey.value, java: java.value, memory: +memory.value, port: +port.value || 0, world: world.value(), mods: mods.value(),
      bluemap: bluemap.input.checked, voice: voice.input.checked, chunky: chunky.input.checked, nightly: nightly.input.checked, time: time.value, boot: boot.input.checked, eula: eula.input.checked }));
    submit.disabled = false;
    if (ok) { ctx.jobs.refresh(); ctx.go(`#/server/${name.value.trim()}`); }
  } },
  h('label', { class: 'field' }, h('span', null, 'Name'), name, h('span', { class: 'hint' }, 'Lowercase letters, digits, - and _. Used for the folder and the service.')),
  h('div', { class: 'field' }, h('span', null, 'Where does the server come from?'), radios), zipBox, linkBox, versionBox, keyBox,
  h('div', { class: 'grid2' }, h('label', { class: 'field' }, h('span', null, 'Memory (GB)'), memory), h('label', { class: 'field' }, h('span', null, 'Game port'), port), javaBox),
  h('div', { class: 'stack' }, bluemap.el, voice.el, chunky.el, boot.el, h('div', { class: 'row' }, nightly.el, h('span', { class: 'dim' }, 'at'), time)),
  h('details', null, h('summary', { style: 'cursor:pointer' }, 'Bring an existing world or extra mods'),
    h('div', { class: 'stack', style: 'margin-top:12px' }, h('div', { class: 'field' }, h('span', null, 'World (.tar.gz)'), world.el), h('div', { class: 'field' }, h('span', null, 'Extra mods (.jar)'), mods.el))),
  eula.el, h('div', null, submit));
  el.append(h('div', { class: 'head' }, h('h1', null, 'New server')), form);
  show();
}
