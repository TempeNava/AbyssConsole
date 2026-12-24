// The task tray: long jobs (backups, downloads, creating servers) report here.
import { get } from '../api.js';
import { h, clear, selecting } from '../ui.js';

export function mountJobs(onFinished) {
  const tray = h('div', { class: 'tray' });
  document.body.append(tray);
  const seen = new Map(); // job id -> last state, to spot jobs that just finished
  const dismissed = new Set();
  let timer;

  async function tick() {
    let jobs = [];
    try { jobs = await get('/api/jobs'); } catch { /* logged out or offline */ }
    let finished = false;
    for (const job of jobs) {
      if (seen.get(job.id) === 'running' && job.state !== 'running') finished = true;
      seen.set(job.id, job.state);
    }
    if (finished) onFinished();
    const visible = jobs.filter((j) => !dismissed.has(j.id) && (j.state === 'running' || Date.now() / 1000 - j.t < 600));
    const open = new Set([...tray.querySelectorAll('details[open]')].map((d) => d.dataset.id));
    if (!selecting(tray)) clear(tray).append(...visible.map((job) => {
      const node = h('details', { class: `job ${job.state}`, 'data-id': job.id, open: open.has(job.id) || (job.state === 'running' && visible.length === 1) },
        h('summary', null, h('span', { class: `lamp ${job.state === 'running' ? 'activating' : job.state === 'failed' ? 'failed' : 'active'}` }),
          h('b', null, job.title), h('span', { class: 'dim small' }, job.state === 'running' ? 'Working' : job.state === 'done' ? 'Done' : 'Failed'),
          job.state !== 'running' && h('button', { class: 'btn quiet small', title: 'Dismiss', 'aria-label': 'Dismiss',
            onclick: (e) => { e.preventDefault(); dismissed.add(job.id); node.remove(); } }, '×')),
        h('pre', null, job.log.join('\n') || 'Starting...'));
      return node;
    }));
    timer = setTimeout(tick, jobs.some((j) => j.state === 'running') ? 1500 : 6000);
  }
  tick();
  return { refresh: () => { clearTimeout(timer); tick(); }, stop: () => { clearTimeout(timer); tray.remove(); } };
}
