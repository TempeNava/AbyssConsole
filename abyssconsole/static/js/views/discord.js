// The optional Discord link: connect the watcher, choose what the status card shows, post tests and recaps.
import { get, post } from '../api.js';
import { h, clear, attempt, confirmBox } from '../ui.js';

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const REFRESH = [[60, 'Every minute'], [120, 'Every 2 minutes'], [300, 'Every 5 minutes'], [600, 'Every 10 minutes'], [1800, 'Every 30 minutes']];

export function mount(el, ctx) {
  const root = h('div');
  const saveBar = h('div');
  el.append(h('div', { class: 'head' }, h('h1', null, 'Discord'), saveBar), root);
  let alive = true;

  const toggle = (label, checked, hint) => { const input = h('input', { type: 'checkbox', checked }); return { input, el: h('label', { class: 'check' }, input, h('span', null, label, hint && h('span', { class: 'hint', style: 'display:block' }, hint))) }; };
  const select = (options, value) => h('select', { style: 'width:auto' }, options.map(([v, l]) => h('option', { value: v, selected: String(v) === String(value) }, l)));

  function connectForm(d, label) {
    const hook = h('input', { type: 'url', placeholder: d.connected ? 'Keep the saved webhook' : 'https://discord.com/api/webhooks/...', autocomplete: 'off' });
    const crash = h('input', { type: 'url', placeholder: 'https://discord.com/api/webhooks/...', autocomplete: 'off' });
    const row = (title, hint, input) => h('label', { class: 'setting' }, h('div', null, h('b', null, title), h('div', { class: 'hint' }, hint)), input);
    return h('div', null,
      row('Webhook link', 'In Discord: channel settings, Integrations, Webhooks, New webhook, Copy webhook URL.', hook),
      row('Crash alert webhook', 'Optional. A separate channel for crash alerts.', crash),
      h('div', { class: 'row end' }, h('button', { class: 'btn primary', onclick: async () => { if (await attempt(() => post('/api/discord/connect', { webhook: hook.value, crash_webhook: crash.value }))) { ctx.jobs.refresh(); setTimeout(load, 4000); } } }, label)));
  }

  function settingsForm(d) {
    const s = d.settings, shown = {};
    const grid = h('div', { class: 'grid2' }, Object.entries(s.show_labels).map(([k, l]) => { const t = toggle(l, s.show[k]); shown[k] = t.input; return t.el; }));
    const refresh = select(REFRESH, s.refresh_seconds), ping = h('input', { type: 'text', value: s.crash_ping, placeholder: '<@&123456789> or @here' });
    const map = h('input', { type: 'url', value: s.map_url, placeholder: 'http://100.x.y.z:8100' });
    const feed = toggle('Post a short message when someone joins or leaves', s.feed, 'New players get a "first time" message.');
    const feedHook = h('input', { type: 'url', placeholder: d.feed_webhook ? 'Saved. Paste a new link to replace it.' : 'Optional: a separate channel for the feed' });
    const weekly = toggle('Weekly recap', s.recap.weekly), daily = toggle('Daily recap', s.recap.daily);
    const day = select(DAYS.map((n, i) => [i, n]), s.recap.weekly_day), hour = select([...Array(24).keys()].map((i) => [i, `${String(i).padStart(2, '0')}:00`]), s.recap.hour);
    const server = select(d.servers.map((n) => [n, n]), d.servers[0]), span = select([[1, 'last day'], [7, 'last week'], [30, 'last 30 days']], 7);
    const save = () => attempt(() => post('/api/discord/settings', {
      show: Object.fromEntries(Object.entries(shown).map(([k, i]) => [k, i.checked])), refresh_seconds: +refresh.value, crash_ping: ping.value, map_url: map.value,
      feed: feed.input.checked, feed_webhook: feedHook.value, recap: { weekly: weekly.input.checked, daily: daily.input.checked, weekly_day: +day.value, hour: +hour.value } }), 'Saved. The watcher applies it within seconds.');
    clear(saveBar).append(h('button', { class: 'btn primary', onclick: save }, 'Save settings'));
    return h('div', { class: 'cards pack' },
      h('div', { class: 'section' }, h('h2', null, 'What the status card shows'), grid),
      h('div', { class: 'section stack' }, h('h2', null, 'Card updates'),
        h('label', { class: 'field' }, h('span', null, 'Refresh the numbers'), refresh, h('span', { class: 'hint' }, 'Each refresh sends commands to the server, which it writes in its log. Longer is quieter.')),
        h('label', { class: 'field' }, h('span', null, 'Map link on the card'), map)),
      h('div', { class: 'section stack' }, h('h2', null, 'Alerts and feed'),
        h('label', { class: 'field' }, h('span', null, 'Mention when the server crashes'), ping, h('span', { class: 'hint' }, 'A role or person to ping. In Discord, copy their ID with developer mode on, and write <@&ROLE_ID> or <@USER_ID>.')),
        feed.el, h('label', { class: 'field' }, h('span', null, 'Feed webhook'), feedHook)),
      h('div', { class: 'section stack' }, h('h2', null, 'Recaps'),
        h('p', { class: 'dim' }, 'A card with players, time played, the busiest hour, top players, uptime and what happened in the world.'),
        h('div', { class: 'row' }, weekly.el, h('span', { class: 'dim' }, 'on'), day, h('span', { class: 'dim' }, 'at'), hour), daily.el),
      h('div', { class: 'section' }, h('h2', null, 'Try it now'),
        h('div', { class: 'row' }, h('span', null, 'Server'), server,
          h('button', { class: 'btn', onclick: () => attempt(() => post('/api/discord/test', { server: server.value }), 'Test message sent') }, 'Send test message')),
        h('div', { class: 'row', style: 'margin-top:12px' }, h('button', { class: 'btn', onclick: () => attempt(() => post('/api/discord/recap', { server: server.value, days: +span.value }), 'Recap posted') }, 'Post a recap for the'), span)));
  }

  async function load() {
    const d = await get('/api/discord').catch(() => null);
    if (!alive || !d) return;
    const ready = d.connected && d.installed && !d.outdated;
    clear(saveBar);
    clear(root).append(
      h('div', { class: `section${ready ? '' : ' narrow'}` },
        h('div', { class: 'row', style: 'margin-bottom:12px' }, h('span', { class: `lamp ${ready ? 'active' : ''}` }),
          h('b', null, ready ? 'Connected' : d.outdated ? 'The watcher needs an update' : 'Not connected'),
          ready && h('span', { class: 'dim' }, `Watching ${d.watchers.join(', ') || 'nothing yet'}, posting to ${d.webhook}`)),
        !ready && h('p', { class: 'dim', style: 'max-width:640px' }, d.outdated
          ? 'The installed watcher is an older version. The new one records who played and when, and reads the settings below.'
          : 'The Discord watcher posts a live status card for each server, alerts when one crashes, and records activity for the Statistics tab. It is optional and runs next to AbyssConsole.'),
        !ready ? connectForm(d, d.outdated ? 'Update the watcher' : 'Connect Discord')
          : h('div', { class: 'row' }, h('button', { class: 'btn', onclick: () => attempt(() => post('/api/discord/connect', {}), 'Updating the watcher').then(() => ctx.jobs.refresh()) }, 'Update the watcher'),
            h('button', { class: 'btn danger', onclick: async () => { if (await confirmBox('Disconnect Discord?', 'The watchers stop. Your settings and the recorded statistics stay.', 'Disconnect', true)) { await attempt(() => post('/api/discord/disconnect', {})); load(); } } }, 'Disconnect'))),
      ready && settingsForm(d));
  }
  const refreshOnJob = () => setTimeout(load, 500);
  window.addEventListener('jobs-finished', refreshOnJob);
  load();
  return () => { alive = false; window.removeEventListener('jobs-finished', refreshOnJob); };
}
