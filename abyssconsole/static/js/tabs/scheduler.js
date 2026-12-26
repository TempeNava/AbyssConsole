// Scheduled tasks: the list, and a form for one task.
import { get, post } from '../api.js';
import { h, clear, attempt, confirmBox, segmented, when, date as dmy, isoDates } from '../ui.js';

const STEPS = { restart: 'Restart server', stop: 'Stop server', start: 'Start server', backup: 'Back up the world', command: 'Run command', say: 'Message players', wait: 'Wait (seconds)' };
const POWER = ['restart', 'stop', 'start'];
const REPEATS = [['once', 'Once'], ['daily', 'Every day'], ['interval', 'Interval'], ['start', 'On start'], ['stop', 'On stop']];
// The browser's own date and time pickers follow its language, so these are typed: dd/mm/yyyy and HH:MM.
const toIso = (text) => { const m = /^(\d{1,2})[/.](\d{1,2})[/.](\d{4})$/.exec(text.trim()); return m ? `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}` : ''; };

const describe = (t) => t.repeat === 'daily' ? `Every day at ${t.time}` : t.repeat === 'once' ? `Once, ${isoDates(t.date)} at ${t.time}`
  : t.repeat === 'interval' ? `Every ${t.every} ${t.unit}` : t.repeat === 'start' ? 'When the server has started' : 'When the server has stopped';

export function mount(el, data) {
  const name = data.name, root = h('div');
  el.append(root);
  let alive = true;

  async function list() {
    let d;
    try { d = await get(`/api/servers/${name}/tasks`); } catch (e) { clear(root).append(h('div', { class: 'empty' }, e.message)); return; }
    if (!alive) return;
    clear(root).append(h('div', { class: 'row end', style: 'margin-bottom:12px' }, h('button', { class: 'btn primary', onclick: () => edit() }, 'Create new task')),
      d.tasks.length ? d.tasks.map((t) => h('div', { class: 'section row' },
        h('div', { class: 'grow' }, h('h2', null, t.name), h('div', { class: 'dim' }, describe(t), t.next && ` · next ${when(t.next)}`, !t.enabled && ' · switched off'),
          h('div', { class: 'dim small' }, t.steps.map((s) => s.value != null ? `${STEPS[s.type]}: ${s.value}` : STEPS[s.type]).join(', then '))),
        h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: t.enabled, 'aria-label': `${t.name} enabled`, onchange: async (e) => { await attempt(() => post(`/api/servers/${name}/tasks`, { ...t, enabled: e.target.checked })); list(); } })),
        h('button', { class: 'btn small', onclick: () => edit(t) }, 'Edit'),
        h('button', { class: 'btn small danger', onclick: async () => { if (await confirmBox('Delete this task?', t.name, 'Delete', true)) { await attempt(() => post(`/api/servers/${name}/rmtask`, { id: t.id }), 'Task deleted'); list(); } } }, 'Delete')))
        : h('div', { class: 'empty boxed' }, h('b', null, 'No scheduled tasks'), h('div', null, 'Create one to run commands, restarts or backups by itself.')));
  }

  function edit(task) {
    const steps = task ? task.steps.map((s) => ({ ...s })) : [{ type: 'restart' }];
    let repeat = task?.repeat || 'daily';
    const title = h('input', { type: 'text', value: task?.name || '', maxLength: 60, placeholder: 'Nightly restart' });
    const time = h('input', { type: 'text', value: task?.time || '05:00', placeholder: 'HH:MM', maxLength: 5 });
    const date = h('input', { type: 'text', value: task?.date ? isoDates(task.date) : dmy(Date.now() / 1000), placeholder: 'dd/mm/yyyy', maxLength: 10 });
    const every = h('input', { type: 'number', min: 1, max: 999, value: task?.every || 6 });
    const unit = h('select', null, ['hours', 'minutes'].map((u) => h('option', { value: u, selected: u === task?.unit }, u)));
    const stepList = h('div', { class: 'steps' }), timing = h('div', { class: 'row' });
    const field = (label, input) => h('label', { class: 'field' }, h('span', null, label), input);

    function drawSteps() {
      const move = (i, by) => { [steps[i], steps[i + by]] = [steps[i + by], steps[i]]; drawSteps(); };
      clear(stepList).append(...steps.map((s, i) => h('div', { class: 'step row' },
        h('select', { 'aria-label': `Step ${i + 1}`, onchange: (e) => { steps[i] = { type: e.target.value }; drawSteps(); } },
          Object.entries(STEPS).filter(([k]) => !((repeat === 'start' || repeat === 'stop') && POWER.includes(k))).map(([k, label]) => h('option', { value: k, selected: k === s.type }, label))),
        ['command', 'say', 'wait'].includes(s.type) ? h('input', { type: s.type === 'wait' ? 'number' : 'text', class: 'grow', value: s.value ?? '', placeholder: s.type === 'command' ? 'save-all' : s.type === 'say' ? 'Restart in one minute' : '60', 'aria-label': 'Value', oninput: (e) => { s.value = e.target.value; } }) : h('span', { class: 'grow' }),
        h('button', { class: 'btn small', 'aria-label': 'Move up', disabled: i === 0, onclick: () => move(i, -1) }, '↑'),
        h('button', { class: 'btn small', 'aria-label': 'Move down', disabled: i === steps.length - 1, onclick: () => move(i, 1) }, '↓'),
        h('button', { class: 'btn small danger', 'aria-label': 'Remove step', disabled: steps.length === 1, onclick: () => { steps.splice(i, 1); drawSteps(); } }, '×'))));
    }
    function drawTiming() {
      clear(timing).append(...(repeat === 'daily' ? [field('Time', time)] : repeat === 'once' ? [field('Date (dd/mm/yyyy)', date), field('Time (24 h)', time)]
        : repeat === 'interval' ? [field('Every', every), field('Unit', unit)] : [h('p', { class: 'dim' }, `Runs each time the server ${repeat === 'start' ? 'finishes starting' : 'stops'}.`)]));
    }
    const setRepeat = (v) => {
      repeat = v;
      if (v === 'start' || v === 'stop') steps.forEach((s, i) => { if (POWER.includes(s.type)) steps[i] = { type: 'say' }; });
      drawTiming(); drawSteps();
    };
    const save = async () => {
      if (await attempt(() => post(`/api/servers/${name}/tasks`, { id: task?.id, enabled: task?.enabled ?? true, name: title.value, repeat, time: time.value, date: toIso(date.value), every: every.value, unit: unit.value, steps }), 'Task saved')) list();
    };
    clear(root).append(h('div', { class: 'section stack' }, field('Task name', title),
      h('div', { class: 'row between' }, h('b', null, 'Steps'), h('button', { class: 'btn small', onclick: () => { if (steps.length < 20) { steps.push({ type: 'say' }); drawSteps(); } } }, 'Add step')),
      stepList, h('b', null, 'Repeat'), segmented('Repeat', REPEATS, repeat, setRepeat), timing,
      h('p', { class: 'hint' }, 'While a task runs, Start, Stop and Restart wait for it. A task missed by more than an hour, for example while the laptop sleeps, waits for its next time.'),
      h('div', { class: 'row end' }, h('button', { class: 'btn', onclick: list }, 'Back'), h('button', { class: 'btn primary', onclick: save }, 'Save task'))));
    drawTiming(); drawSteps();
    title.focus();
  }

  list();
  return { dispose: () => { alive = false; } };
}
