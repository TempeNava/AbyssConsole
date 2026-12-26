import { get, post } from '../api.js';
import { h, clear, attempt, confirmBox, typeToConfirm, icon, bytes } from '../ui.js';

export function mount(el, data, ctx) {
  const name = data.name, root = h('div'); el.append(root);
  const inputs = {};

  async function load() {
    const [o, sys] = await Promise.all([get(`/api/servers/${name}/options`), get('/api/system').catch(() => null)]).catch(() => [null]);
    if (!o) return;
    const field = (def) => {
      const value = o.props?.[def.key] ?? '';
      let input;
      if (def.kind === 'bool') input = h('input', { type: 'checkbox', checked: value === 'true' });
      else if (def.kind === 'choice') input = h('select', null, def.choices.map((c) => h('option', { value: c, selected: c === value }, c)));
      else input = h('input', { type: def.kind === 'int' ? 'number' : 'text', value });
      inputs[def.key] = input;
      return def.kind === 'bool' ? h('label', { class: 'check' }, input, h('span', null, def.label)) : h('label', { class: 'field' }, h('span', null, def.label), input);
    };
    const memory = h('input', { type: 'number', min: 1, max: 64, value: o.memory });
    const total = sys ? Math.floor(sys.mem_total / 2 ** 30) : 32;
    const slider = h('input', { type: 'range', min: 1, max: Math.max(total, o.memory), value: o.memory, 'aria-label': 'Memory in GB', oninput: () => { memory.value = slider.value; advise(); } });
    const advice = h('p', { class: 'hint' });
    const advise = () => { advice.textContent = +memory.value > total - 3 ? `This laptop has ${bytes(sys?.mem_total)}. Leave at least 3 GB for the system.` : 'Big modpacks are happy with 8 to 10 GB. More is not always faster.'; };
    memory.addEventListener('input', () => { slider.value = memory.value; advise(); });
    advise();
    const info = h('textarea', { rows: 4, maxLength: 500, value: o.info, placeholder: 'ModPack: Industrial Village\nVersion: 1.12\nMod you need to add: Simple Voice Chat' });
    const port = h('input', { type: 'number', min: 1024, max: 65535, value: o.port ?? '' });
    const aikar = h('input', { type: 'checkbox', checked: o.aikar }), boot = h('input', { type: 'checkbox', checked: o.boot });
    const night = h('input', { type: 'checkbox', checked: o.nightly.enabled }), time = h('input', { type: 'text', value: o.nightly.time, style: 'width:90px' });
    const days = h('input', { type: 'number', min: 1, max: 30, value: o.nightly.days, style: 'width:80px' });
    const extras = Object.fromEntries(Object.entries(o.extras).map(([key, on]) => [key, h('input', { type: 'checkbox', checked: on })]));
    const copyName = h('input', { type: 'text', placeholder: `${name}-2`, 'aria-label': 'Name of the copy', style: 'max-width:240px' }), withWorld = h('input', { type: 'checkbox' });
    const copy = async () => { if (await attempt(() => post(`/api/servers/${name}/duplicate`, { name: copyName.value.trim(), world: withWorld.checked }), 'Copying. Watch the task list.')) ctx.jobs.refresh(); };
    const save = async () => {
      const props = {};
      for (const def of o.defs) { // only what changed, so settings the file does not have yet are left alone
        const i = inputs[def.key], value = def.kind === 'bool' ? String(i.checked) : i.value;
        if (value !== (o.props?.[def.key] ?? (def.kind === 'bool' ? 'false' : ''))) props[def.key] = def.kind === 'bool' ? i.checked : i.value;
      }
      const body = { info: info.value, port: +port.value || 0, memory: +memory.value, aikar: aikar.checked, boot: boot.checked, nightly: { enabled: night.checked, time: time.value, days: +days.value } };
      if (o.props) body.props = props;
      const changed = Object.entries(extras).filter(([key, box]) => box.checked !== o.extras[key]);
      if (changed.length) body.extras = Object.fromEntries(changed.map(([key, box]) => [key, box.checked]));
      const r = await attempt(() => post(`/api/servers/${name}/options`, body), 'Saved');
      if (r) await load(); // shows what is now saved and puts the save bar away
      if (r?.restart_needed && await confirmBox('Restart now?', 'Most settings apply after a restart.', 'Restart')) await attempt(() => post(`/api/servers/${name}/restart`));
    };
    const savebar = h('div', { class: 'savebar', hidden: true, role: 'status' }, h('span', null, 'Unsaved changes'),
      h('button', { class: 'btn', onclick: load }, 'Discard'), h('button', { class: 'btn primary', onclick: save }, 'Save settings'));
    const dirty = (e) => { if (!e.target.closest('.apart')) savebar.hidden = false; };
    const settings = h('div', { class: 'cards', oninput: dirty, onchange: dirty },
      h('div', { class: 'section stack' }, h('h2', null, icon('world'), 'Game settings'),
        !o.props && h('div', { class: 'panel warn' }, 'server.properties does not exist yet. Start the server once, then come back here.'),
        o.props && o.defs.map(field)),
      h('div', { class: 'section stack' }, h('h2', null, icon('overview'), 'Info for players'),
        h('label', { class: 'field' }, h('span', null, 'Shown on the Overview and the Discord card. The address and map link are added for you.'), info)),
      h('div', { class: 'section stack' }, h('h2', null, icon('performance'), 'Performance and startup'),
        h('label', { class: 'field' }, h('span', null, 'Memory (GB)'), memory), slider, advice,
        h('label', { class: 'field' }, h('span', null, 'Game port (25565 is the normal one)'), port),
        h('label', { class: 'check' }, aikar, h('span', null, 'Optimised Java flags (recommended for modded servers)')),
        h('label', { class: 'check' }, boot, h('span', null, 'Start this server when the laptop boots (only one server can)'))),
      h('div', { class: 'section stack' }, h('h2', null, icon('mods'), data.plugins ? 'Optional plugins' : 'Optional mods'),
        [['bluemap', 'BlueMap live web map'], ['voice', 'Simple Voice Chat'], ['chunky', 'Chunky (pre-generate the world)']].map(([key, label]) => h('label', { class: 'check' }, extras[key], h('span', null, label))),
        h('p', { class: 'hint' }, `Save, then restart: the ${data.plugins ? 'plugin' : 'mod'} is downloaded or removed. A removed file goes to the Trash. Voice chat also needs the mod on every player\'s computer.`)),
      h('div', { class: 'section stack' }, h('h2', null, icon('backups'), 'Nightly backup and restart'),
        h('label', { class: 'check' }, night, h('span', null, 'Back up and restart every night')),
        h('div', { class: 'row' }, h('span', null, 'Restart at'), time, h('span', null, 'and keep backups for'), days, h('span', null, 'days'))),
      h('div', { class: 'section stack apart' }, h('h2', null, icon('copy'), 'Copy this server'),
        h('p', { class: 'dim' }, `A new server with the same ${data.plugins ? 'plugins' : 'mods'} and settings.`), copyName,
        h('label', { class: 'check' }, withWorld, h('span', null, 'Copy the world too (stop the server first)')),
        h('button', { class: 'btn', onclick: copy }, 'Copy server')),
      h('div', { class: 'section apart' }, h('h2', { style: 'color:var(--red)' }, icon('trash'), 'Delete this server'),
        h('p', { class: 'dim' }, 'The server stops and its folder moves to ~/abyssconsole-trash, so you can still get it back. Choosing permanent erases it.'),
        h('div', { class: 'row' },
          h('button', { class: 'btn danger', onclick: () => del(false) }, 'Delete server'),
          h('button', { class: 'btn quiet', onclick: () => del(true) }, 'Erase permanently'))));
    clear(root).append(h('div', { class: 'row end', style: 'margin-bottom:12px' },
      h('button', { class: 'btn', onclick: () => { ctx.openConfigs = ['server.properties']; ctx.go(`#/server/${name}/configs`); } }, 'Open server.properties')), settings, savebar);
  }
  async function del(permanent) {
    if (!await typeToConfirm(permanent ? `Erase ${name} permanently?` : `Delete ${name}?`, permanent ? 'Everything in its folder, including backups, is erased for good.' : 'The server is stopped and its folder is moved to the trash folder.', name, permanent ? 'Erase' : 'Delete')) return;
    if (await attempt(() => post(`/api/servers/${name}/delete`, { confirm: name, permanent }))) { ctx.jobs.refresh(); ctx.go('#/'); }
  }
  load();
}
