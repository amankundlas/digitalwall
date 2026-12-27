import { h, icon, api, Data, now, plus, longDay, shortDay, when, evTime, isBar } from './common.js';
import { Devices } from './devices.js';

const S = { tab: 'cal', list: 0, days: 14, form: null, note: '' };
const main = h('main'), nav = h('nav', { 'aria-label': 'Screens' });
document.body.append(main, nav);
const dark = matchMedia('(prefers-color-scheme: dark)');
const paint = () => { document.documentElement.dataset.theme = dark.matches ? 'dark' : 'light'; };
dark.addEventListener('change', paint); paint();
const D = new Data(() => draw());
const house = new Devices(D, { draw: () => S.tab === 'house' && !S.form && draw(true), note: (m) => { S.note = m; draw(true); setTimeout(() => { if (S.note === m) { S.note = ''; if (!S.form) draw(true); } }, 5000); }, unlock: (then) => unlock(() => { shut(); then(); }),
  ask: (title, text, ok, then) => open(() => [formHead(title), text && h('p', null, text), h('button', { class: 'primary', onclick: () => { shut(); then(); } }, ok)]),
  live: (name, el, stop) => { S.stop = stop; const page = [formHead(name), el]; open(() => page); } });
const typing = () => main.contains(document.activeElement) && document.activeElement.matches('input, select');

const chip = (label, on, act, color) => h('button', { class: 'chip', 'aria-pressed': String(!!on), onclick: act, color }, color && h('i', { class: 'dot' }), label);
const tick = (name, done, act, color, extra) => h('button', { class: 'tick' + (done ? ' done' : ''), 'aria-pressed': String(done), onclick: act, color }, h('span', { class: 'box' + (done ? ' on' : '') }, done && icon('check', 20, 3.6)), h('span', { class: 'name' }, name), extra && h('span', { class: 'extra' }, extra));
const head = (title, right) => h('header', null, h('h1', null, title), right);
const calOf = (e) => D.s.calendars.find((c) => c.key === e.cal) || { color: '#C6C1CF', name: '' };
async function send(path, data) { try { await api(path, data); S.note = ''; D.check(); return true; } catch (e) { S.note = e.message; draw(true); return false; } }

function draw(force) {
  if (!D.s || (house.dragging && S.tab === 'house') || (S.form && !force) || (typing() && !force)) return;
  if (S.stop && !S.form) { S.stop(); S.stop = null; }
  if ((S.tab === 'house') !== house.showing) S.tab === 'house' ? house.show() : house.hide();
  const t = now(), tab = (id, ic, label) => h('button', { 'aria-current': S.tab === id ? 'page' : null, onclick: () => { S.tab = id; S.form = null; S.note = ''; scrollTo(0, 0); draw(true); } }, icon(ic, 24), label);
  main.replaceChildren(...[S.form ? S.form(t) : { cal: calendar, chores, lists, meals, house: () => [head('Devices'), ...house.view()] }[S.tab](t)].flat().filter(Boolean), S.note ? h('p', { class: 'err', role: 'alert' }, S.note) : '');
  nav.replaceChildren(tab('cal', 'cal', 'Calendar'), tab('chores', 'star', 'Chores'), tab('lists', 'list', 'Lists'), tab('meals', 'meal', 'Meals'), D.s.devices ? tab('house', 'bulb', 'Devices') : '');
}
const open = (form) => { S.form = form; S.note = ''; draw(true); scrollTo(0, 0); };
const shut = () => { document.activeElement?.blur(); S.form = null; S.note = ''; draw(true); };
const formHead = (title) => head(title, h('button', { class: 'round', 'aria-label': 'Close', onclick: shut }, icon('x', 22, 2.8)));

function calendar(t) {
  const data = D.want('events', `events?start=${t.date}&days=${S.days}`, 'events');
  const row = (e, day) => { const x = isBar(e) ? h('span', { class: 'bar', color: calOf(e).color }, e.title) : h('span', { class: 'line', color: calOf(e).color }, h('i', { class: 'dot' }), h('span', { class: 'name' }, e.title), h('span', { class: 'at' }, evTime(e))); return h('button', { onclick: () => (e.editable ? unlock(() => eventForm(e)) : open(() => [formHead(calOf(e).name), h('h2', null, e.title), h('p', null, longDay(day) + (isBar(e) ? '' : ', ' + evTime(e))), e.location && h('p', null, e.location), h('p', { class: 'soft' }, 'View only here. Change it in its own calendar app.')])) }, x); };
  return [head('Calendar', D.s.calendars.some((c) => c.edit) && h('button', { class: 'round go', 'aria-label': 'Add event', onclick: () => unlock(() => eventForm(null)) }, icon('plus', 26, 3))),
    ...Array.from({ length: S.days }, (_, i) => plus(t.date, i)).map((day, i) => h('div', { class: 'day' + (i ? '' : ' today') }, h('div', { class: 'when' }, h('b', null, shortDay(day, t.date))), h('div', { class: 'what' }, (data?.[day] || []).map((e) => row(e, day)), data && !data[day]?.length && h('div', { class: 'none' }, 'Nothing planned')))),
    S.days < 60 && h('button', { class: 'quiet', onclick: () => { S.days = Math.min(60, S.days + 23); draw(); } }, 'Show more days')];
}
function unlock(then) {
  if (!D.s.pin_set) { S.note = 'Set FRAME_PIN in .env to change calendars here.'; return draw(true); }
  if (D.s.unlocked * 1000 > Date.now() - D.ok + 3000) return then();
  const pin = h('input', { type: 'password', inputmode: 'numeric', autocomplete: 'off', maxlength: 4, 'aria-label': 'Calendar PIN' });
  open(() => [formHead('Calendar PIN'), h('p', { class: 'soft' }, 'Unlocks calendar changes for 5 minutes.'), h('form', { onsubmit: async (e) => { e.preventDefault(); if (await send('pin', { pin: pin.value })) { D.s.unlocked = 300; D.ok = Date.now(); then(); } else { pin.value = ''; pin.focus(); } } }, pin, h('button', { class: 'primary', type: 'submit' }, 'Unlock'))]);
  pin.focus();
}
function eventForm(e) {
  const t = now(), cals = D.s.calendars.filter((c) => c.edit), f = { cal: e?.cal || cals[0].key, all: !!e?.all_day };
  const next = String(Math.min(23, +t.time.slice(0, 2) + 1)).padStart(2, '0') + ':00';
  const title = h('input', { value: e?.title || '', placeholder: 'What’s happening?', 'aria-label': 'What’s happening?', maxlength: 200 }), date = h('input', { type: 'date', value: e?.date || t.date, required: true }), time = h('input', { type: 'time', value: e?.time || next });
  const pick = (items, value) => { const s = h('select', null, items.map(([v, l]) => h('option', { value: v }, l))); s.value = value; return s; };
  const lens = [[30, '30 min'], [60, '1 hour'], [90, '1 hr 30 min'], [120, '2 hours'], [180, '3 hours'], [240, '4 hours']], days = [[1440, '1 day'], [2880, '2 days'], [4320, '3 days'], [10080, '7 days']];
  if (e) { const l = e.all_day ? days : lens; if (!l.some(([n]) => n === e.minutes)) l.unshift([e.minutes, e.all_day ? `${e.minutes / 1440} days` : e.minutes >= 60 ? `${Math.floor(e.minutes / 60)} hr ${e.minutes % 60} min` : `${e.minutes} min`]); }
  const len = pick(lens, e && !e.all_day ? e.minutes : 60), span = pick(days, e?.all_day ? e.minutes : 1440), rep = pick([['never', 'Never'], ['daily', 'Every day'], ['weekly', 'Every week'], ['monthly', 'Every month']], 'never');
  let busy = false;
  const save = async (ev) => {
    ev.preventDefault(); if (busy) return; busy = true;
    const ok = await send(e ? 'calendar/change' : 'calendar/add', { id: e?.id, repeats: e?.repeats, cal: f.cal, title: title.value, date: date.value, time: f.all ? null : time.value.slice(0, 5), minutes: +(f.all ? span : len).value, all_day: f.all, repeat: rep.value });
    busy = false; if (ok) shut();
  };
  open(() => [formHead(e ? (e.repeats ? 'Change this day' : 'Change event') : 'Add event'), h('form', { onsubmit: save }, title, h('div', { class: 'wrap' }, (e?.repeats ? cals.filter((c) => c.key === e.cal) : cals).map((c) => chip(c.name, f.cal === c.key, () => { f.cal = c.key; draw(true); }, c.color))),
    h('div', { class: 'half' }, h('label', null, 'Day', date), f.all ? h('label', null, 'How long', span) : h('label', null, 'Time', time)), h('div', { class: 'wrap' }, chip('All day', f.all, () => { f.all = !f.all; draw(true); })), h('div', { class: 'half' }, !f.all && h('label', null, 'Length', len), !e && h('label', null, 'Repeat', rep)), h('button', { class: 'primary', type: 'submit' }, 'Save'))]);
}
const ask = (title, text, ok, act) => open(() => [formHead(title), h('p', null, text), h('button', { class: 'primary', onclick: async () => { if (await act()) { shut(); await D.check(); draw(true); } } }, ok)]);
function nameForm(title, hint, path, more = {}, limit = 30) { // more: extra labelled boxes, {key: [label, element, read]}
  const name = h('input', { placeholder: hint, 'aria-label': hint, maxlength: limit, autocomplete: 'off' });
  const save = async (e) => { e.preventDefault(); if (await send(path, { name: name.value, ...Object.fromEntries(Object.entries(more).map(([k, [, el, read]]) => [k, read(el.value)])) })) { shut(); await D.check(); draw(true); } };
  open(() => [formHead(title), h('form', { onsubmit: save }, name, Object.values(more).map(([label, el]) => h('label', null, label, el)), h('button', { class: 'primary', type: 'submit' }, 'Save'))]);
  name.focus();
}
const options = (items) => h('select', null, items.map(([v, l]) => h('option', { value: v }, l)));
const addList = () => nameForm('Add list', 'List name', 'lists/new');
const addPerson = () => nameForm('Add person', 'Name', 'people/new', { stars: ['Stars needed for a reward', options([[0, 'No rewards'], ...[10, 15, 20, 30].map((n) => [n, `${n} stars`])]), Number], reward: ['Reward, if any', h('input', { maxlength: 60, autocomplete: 'off' }), String] });
function addChore(who) {
  nameForm(`Add chore for ${who}`, 'What needs doing?', 'chores/add', { who: ['Who', Object.assign(options(D.s.people.map((p) => [p.name, p.name])), { value: who }), String], part: ['When', options(['Morning', 'Afternoon', 'Evening'].map((p) => [p, p])), String], repeat: ['Repeat', Object.assign(options([['once', 'Just once'], ['daily', 'Every day'], ['weekdays', 'Weekdays'], ['weekly', 'Every week']]), { value: 'daily' }), String] }, 120);
}
function lists() {
  const all = D.want('lists', 'lists', 'lists') || [], l = all[S.list] || all[0];
  if (!l) return [head('Lists'), h('button', { class: 'primary', onclick: addList }, 'Add list')];
  const input = h('input', { placeholder: 'Add an item', 'aria-label': 'Add an item', maxlength: 120, enterkeyhint: 'done', autocomplete: 'off' });
  const add = async (e) => { e.preventDefault(); const v = input.value.trim(); if (v && await send('lists/add', { list: l.name, items: [v] })) { input.value = ''; await D.load('lists'); draw(true); main.querySelector('form input')?.focus(); } };
  return [head(l.name, h('span', null, `${l.items.filter((i) => !i.done).length} left`)), h('div', { class: 'wrap' }, all.map((x, i) => chip(x.name, x === l, () => { S.list = i; draw(true); })), chip('+ Add list', false, addList)),
    h('form', { class: 'inline', onsubmit: add }, input, h('button', { class: 'primary', type: 'submit' }, 'Add')),
    ...[...new Set(l.items.map((i) => i.section))].map((s) => h('div', null, S.list === 0 && h('h3', null, s), l.items.filter((i) => i.section === s).map((i) => tick(i.name, !!i.done, () => { i.done = i.done ? 0 : 1; draw(true); send('lists/item/' + i.id, { done: !!i.done }); }, '#E0735D', i.qty)))),
    l.items.some((i) => i.done) && h('button', { class: 'quiet', onclick: () => send('lists/clear', {}) }, 'Clear checked'),
    l.added && h('button', { class: 'quiet', onclick: () => ask(`Remove the list “${l.name}”?`, 'Everything on it goes too.', 'Remove', async () => { const ok = await send('lists/remove', { name: l.name }); if (ok) S.list = 0; return ok; }) }, 'Remove this list')];
}
function chores() {
  const c = D.want('chores', 'chores', 'chores') || { chores: [], stars: {} };
  return [head('Chores', h('span', null, `${c.chores.filter((x) => x.done).length} of ${c.chores.length} done`)), ...D.s.people.map((p) => { const mine = c.chores.filter((x) => x.who === p.name); return h('section', { class: 'person', color: p.color }, h('div', { class: 'top' }, h('span', null, p.name), h('span', null, p.goal ? `${c.stars[p.name] || 0} of ${p.goal} stars` : `${mine.filter((x) => x.done).length} of ${mine.length}`)), h('div', { class: 'jobs' }, mine.map((x) => tick(x.name, x.done, () => { x.done = !x.done; draw(true); send('chores/' + x.id, { done: x.done }); }, p.color)), !mine.length && h('p', { class: 'soft' }, 'No chores today.'), h('div', { class: 'wrap' }, h('button', { class: 'link', onclick: () => addChore(p.name) }, 'Add chore'),
    p.added && h('button', { class: 'link', onclick: () => ask(`Remove ${p.name}?`, 'Their chore list goes too.', 'Remove', () => send('people/remove', { name: p.name })) }, 'Remove person')))); }),
    h('button', { class: 'quiet', onclick: addPerson }, 'Add person')];
}
function meals(t) {
  const m = D.want('meals', `meals?start=${t.date}`, 'meals');
  const edit = (day, name) => { const i = h('input', { value: name || '', placeholder: 'What’s for dinner?', 'aria-label': 'Dinner', maxlength: 120 }); open(() => [formHead(shortDay(day, t.date) + ', dinner'), h('form', { onsubmit: async (e) => { e.preventDefault(); if (await send('meals', { day, slot: 'dinner', name: i.value })) shut(); } }, i, h('div', { class: 'wrap' }, (m.often || []).map((o) => chip(o, false, () => { i.value = o; }))), h('button', { class: 'primary', type: 'submit' }, 'Save'))]); };
  return [head('Dinners'), ...Object.entries(m?.days || {}).map(([day, x]) => h('button', { class: 'food', onclick: () => edit(day, x.dinner) }, h('b', null, shortDay(day, t.date)), h('span', { class: x.dinner ? '' : 'soft' }, x.dinner || 'Not set')))];
}
D.start();
document.addEventListener('visibilitychange', () => { if (!document.hidden) return D.check(); if (S.stop) shut(); });
