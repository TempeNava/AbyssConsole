// File manager for the server folders, Downloads and the trash.
import { get, post, upload } from '../api.js';
import { h, clear, attempt, confirmBox, promptBox, bytes, when, icon } from '../ui.js';

const TEXT = /\.(toml|json5?|conf|cfg|properties|txt|ya?ml|snbt|log|md|js|zs|sh|ini|csv|mcmeta|bak)$/i;

export function mount(el, ctx, path) {
  const go = (p) => ctx.go(p ? `#/files/${encodeURIComponent(p)}` : '#/files');
  const join = (name) => (path ? `${path}/${name}` : name);
  const q = (p) => encodeURIComponent(p);
  const body = h('div');
  const parts = path ? path.split('/') : [];
  const crumbs = h('nav', { class: 'row crumbs', 'aria-label': 'Folder path' }, h('a', { href: '#/files' }, 'Files'),
    parts.map((part, i) => ['/', h('a', { href: `#/files/${q(parts.slice(0, i + 1).join('/'))}` }, part)]));
  el.append(h('div', { class: 'head' }, h('h1', null, 'Files')), h('div', { class: 'stack' }, crumbs, body));

  const act = async (action, target, extra, done) => {
    if (await attempt(() => post('/api/fs', { action, path: target, ...extra }), done)) load();
  };

  const picker = h('input', { type: 'file', multiple: true, hidden: true, onchange: async () => {
    for (const file of picker.files) {
      status.textContent = `Uploading ${file.name}...`;
      await attempt(() => upload(file, 'file', (f) => { status.textContent = `Uploading ${file.name}: ${Math.round(f * 100)}%`; }, path), `Uploaded ${file.name}`);
    }
    status.textContent = ''; picker.value = '';
    load();
  } });
  const status = h('span', { class: 'dim small', role: 'status' });
  const toolbar = () => path && parts[0] !== 'Trash' && h('div', { class: 'row' }, picker,
    h('button', { class: 'btn primary', onclick: () => picker.click() }, 'Upload files'),
    h('button', { class: 'btn', onclick: async () => { const name = await promptBox('New folder', 'Name', '', 'Create'); if (name) act('mkdir', path, { name }); } }, 'New folder'),
    status);

  async function edit(file) {
    const r = await attempt(() => get(`/api/fs-text?path=${q(file)}`));
    if (!r) return;
    const editor = h('textarea', { class: 'editor', spellcheck: false, value: r.text, 'aria-label': 'File contents' });
    clear(body).append(h('div', { class: 'stack' }, h('div', { class: 'mono dim' }, file), editor, h('div', { class: 'row' },
      h('button', { class: 'btn primary', onclick: () => attempt(() => post('/api/fs', { action: 'save', path: file, text: editor.value }), 'Saved. The old version is kept as .bak') }, 'Save file'),
      h('button', { class: 'btn', onclick: load }, 'Close'))));
  }

  function row(item) {
    const full = join(item.name), trash = parts[0] === 'Trash';
    const kind = icon(item.dir ? 'files' : 'configs');
    const open = item.dir ? () => go(full) : TEXT.test(item.name) && item.size <= 400000 ? () => edit(full) : null;
    const small = (label, onclick, cls = '') => h('button', { class: `btn small ${cls}`, onclick }, label);
    return h('tr', null,
      h('td', { class: 'fname' }, open ? h('button', { class: 'sort', onclick: open }, kind, item.name) : h('span', null, kind, item.name)),
      h('td', { class: 'num dim' }, item.dir || item.size == null ? '' : bytes(item.size)),
      h('td', { class: 'num dim' }, item.time ? when(item.time) : ''),
      h('td', null, path && h('div', { class: 'row end' },
        h('a', { class: 'btn small', href: `/api/fs-download?path=${q(full)}`, download: '', style: 'text-decoration:none' }, item.dir ? 'Download zip' : 'Download'),
        !trash && /\.zip$/i.test(item.name) && small('Unzip', () => act('unzip', full, {}, 'Unzipped')),
        !trash && small('Rename', async () => { const name = await promptBox(`Rename ${item.name}`, 'New name', item.name, 'Rename'); if (name && name !== item.name) act('rename', full, { name }); }),
        small('Delete', async () => {
          if (await confirmBox(`Delete ${item.name}?`, trash ? 'It is erased for good.' : 'It moves to the Trash folder, so you can still download it.', 'Delete', true)) act('delete', full);
        }, 'danger'))));
  }

  async function load() {
    const r = await attempt(() => get(`/api/fs?path=${q(path)}`));
    if (!r) return;
    clear(body).append(h('div', { class: 'stack' }, toolbar(),
      r.items.length ? h('div', { style: 'overflow-x:auto' }, h('table', null, h('tbody', null, r.items.map(row))))
        : h('div', { class: 'empty' }, 'This folder is empty.'),
      !path && h('p', { class: 'hint' }, 'One folder per server, plus Downloads and Trash. To add mods, open the server, then data, then mods (plugins on a Paper server).')));
  }
  load();
  return () => {};
}
