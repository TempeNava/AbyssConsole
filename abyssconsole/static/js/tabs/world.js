import { post } from '../api.js';
import { h, attempt, toast, confirmBox } from '../ui.js';

export function mount(el, data) {
  const name = data.name, result = h('pre', { class: 'console', style: 'height:auto;min-height:60px;max-height:240px' }, 'Output appears here.');
  const run = (path, body, success) => attempt(async () => {
    const r = await post(`/api/servers/${name}/world/${path}`, body);
    result.textContent = r.output;
    // Chunky asks for this before it cancels or replaces a task
    if (path === 'chunky' && body.action !== 'confirm' && /chunky confirm/i.test(r.output) && await confirmBox('Chunky asks to confirm', r.output, 'Confirm')) await run(path, { action: 'confirm' });
  }, success);
  const dim = h('select', null, [['minecraft:overworld', 'Overworld'], ['minecraft:the_nether', 'Nether'], ['minecraft:the_end', 'End']].map(([v, l]) => h('option', { value: v }, l)));
  const shape = h('select', null, h('option', { value: 'square' }, 'Square'), h('option', { value: 'circle' }, 'Circle'));
  const x = h('input', { type: 'number', value: 0 }), z = h('input', { type: 'number', value: 0 }), radius = h('input', { type: 'number', value: 3000, min: 16 });
  const note = data.state === 'active' ? null : h('div', { class: 'panel warn', style: 'margin-bottom:22px' }, 'These tools talk to the running game. Start the server first.');
  el.append(note,
    h('div', { class: 'section' }, h('h2', null, 'Pre-generate terrain (Chunky)'),
      h('p', { class: 'dim' }, 'Creates the world around a point now, so players do not cause lag by exploring. Needs Chunky (Optional ' + (data.plugins ? 'plugins' : 'mods') + ' in Settings).'),
      h('div', { class: 'grid2' }, h('label', { class: 'field' }, h('span', null, 'Dimension'), dim), h('label', { class: 'field' }, h('span', null, 'Shape'), shape),
        h('label', { class: 'field' }, h('span', null, 'Centre X'), x), h('label', { class: 'field' }, h('span', null, 'Centre Z'), z), h('label', { class: 'field' }, h('span', null, 'Radius in blocks'), radius)),
      h('div', { class: 'row', style: 'margin-top:14px' },
        h('button', { class: 'btn primary', onclick: () => run('chunky', { action: 'start', world: dim.value, shape: shape.value, x: +x.value, z: +z.value, radius: +radius.value }, 'Generation started') }, 'Start'),
        ['progress:Check progress', 'pause:Pause', 'continue:Continue', 'cancel:Cancel'].map((s) => { const [a, l] = s.split(':'); return h('button', { class: 'btn', onclick: () => run('chunky', { action: a }) }, l); }))),
    h('div', { class: 'section' }, h('h2', null, 'Live map (BlueMap)'),
      h('p', { class: 'dim' }, 'The map updates by itself. Use these if it looks out of date.'),
      h('div', { class: 'row' }, h('button', { class: 'btn', onclick: () => run('bluemap', { action: 'update' }, 'Map update requested') }, 'Update the map now'),
        h('button', { class: 'btn', onclick: () => run('bluemap', { action: 'start' }) }, 'Start rendering'), h('button', { class: 'btn', onclick: () => run('bluemap', { action: 'stop' }) }, 'Stop rendering'))),
    result);
}
