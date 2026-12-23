import { post } from '../api.js';
import { h, attempt, confirmBox } from '../ui.js';
import { picker } from '../components/picker.js';

export function mount(el, data, ctx) {
  const name = data.name, managed = data.managed;
  const go = async (body) => {
    if (!await confirmBox(`Update ${name}?`, 'A backup of the world is made first. The server stops during the update and starts again afterwards if it was running.', 'Update')) return;
    if (await attempt(() => post(`/api/servers/${name}/update`, body), 'Update started. Watch the task list.')) ctx.jobs.refresh();
  };
  if (managed) {
    const version = h('input', { type: 'text', placeholder: 'Newest' });
    el.append(h('div', { class: 'stack', style: 'max-width:520px' }, h('h2', null, 'Update the modpack'),
      h('p', { class: 'dim' }, `This server downloads its pack from ${data.kind === 'MODRINTH' ? 'Modrinth' : 'CurseForge'} each time it starts. Leave the version empty for the newest one, or enter a ${data.kind === 'MODRINTH' ? 'version number' : 'file id'} to pin it.`),
      h('label', { class: 'field' }, h('span', null, 'Version'), version),
      h('div', null, h('button', { class: 'btn primary', onclick: () => go({ version: version.value }) }, 'Update'))));
  } else {
    const zip = picker({ kind: 'zip' });
    el.append(h('div', { class: 'stack', style: 'max-width:620px' }, h('h2', null, 'Update from a new server zip'),
      h('p', { class: 'dim' }, 'Your world, settings, whitelist and the BlueMap, Chunky and Voice Chat mods are kept. Everything else in mods and config is replaced by the new zip.'),
      zip.el, h('div', null, h('button', { class: 'btn primary', onclick: () => zip.value() ? go({ file: zip.value() }) : attempt(async () => { throw new Error('Pick a zip first.'); }) }, 'Update'))));
  }
}
