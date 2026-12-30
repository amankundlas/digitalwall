import { h, icon, SKY, sky, api, Data, now, nowMs, plus, weekday, say, longDay, shortDay, toMins, fromMins, clock, when, evTime, isBar, ago, lengthText } from './common.js';
import { Slideshow } from './slideshow.js';
import { Devices } from './devices.js';

const saved = () => { try { return JSON.parse(localStorage.getItem('hidden') || '[]'); } catch { return []; } };
const S = { screen: 'home', from: null, month: null, off: new Set(saved()), paused: false, dialog: null, nightNow: false, touched: Date.now(), removing: false };
const small = { get on() { try { return localStorage.getItem('calendar') === 'hidden'; } catch { return !!this.now; } }, set on(v) { this.now = v; try { localStorage.setItem('calendar', v ? 'hidden' : 'shown'); } catch { /* lasts until the page reloads */ } } }; // each screen remembers its own choice
const stage = h('div', { id: 'stage' }), photoBox = h('div', { id: 'photos' }), body = h('div', { id: 'body' }), rail = h('nav', { id: 'rail', 'aria-label': 'Screens' }), layer = h('div', { id: 'layer' }), arena = h('div', { id: 'arena', hidden: true }), night = h('button', { id: 'night', 'aria-label': 'Wake the screen', onclick: wake });
stage.append(photoBox, body, rail, arena, layer, night);
document.body.append(stage);
const show = new Slideshow(photoBox);
const D = new Data(changed);
const house = new Devices(D, { draw: () => S.screen === 'devices' && draw(), note, ask: confirm, unlock: guard, live: (name, el, stop) => { const page = box('livebox', name, el); dialog({ view: () => page, gone: stop, stay: Date.now() + 300000 }); } });
let down = false, waiting = false, minute = '';

function fit() {
  const z = Math.min(innerWidth / 1920, innerHeight / 1080);
  stage.style.zoom = z;
  stage.style.left = Math.max(0, (innerWidth / z - 1920) / 2) + 'px';
  stage.style.top = Math.max(0, (innerHeight / z - 1080) / 2) + 'px';
}
addEventListener('resize', fit); fit();
addEventListener('pointerdown', () => { down = true; S.touched = Date.now(); }, true);
for (const e of ['pointerup', 'pointercancel']) addEventListener(e, () => { down = false; S.touched = Date.now(); if (waiting) setTimeout(draw, 60); }, true);
addEventListener('keydown', (e) => { S.touched = Date.now(); if (e.key === 'Escape') close(); });

function changed(what) {
  if (!D.s) return;
  if (what === 'slides') show.set(D.live.slides.value || []);
  draw();
}
const go = (screen) => () => { document.getElementById('note')?.remove(); S.screen = screen; S.dialog = null; S.removing = false; S.paused = false; if (screen === 'week') S.from = null; draw(); };
const close = () => { S.dialog = null; draw(); };
const dialog = (d) => { S.dialog = d; draw(); };
function wake() { S.nightNow = false; S.touched = Date.now(); S.screen = 'home'; S.dialog = null; draw(); }

function isNight(t) {
  if (S.nightNow) return true;
  const n = D.s.night; if (!n.enabled || Date.now() < S.touched + (S.game ? 600000 : 60000)) return false;
  const a = toMins(n.start), b = toMins(n.end);
  return a <= b ? t.mins >= a && t.mins < b : t.mins >= a || t.mins < b;
}
function theme(t) {
  if (D.s.theme !== 'auto') return D.s.theme;
  const d = D.s.weather?.days[t.date];
  return t.mins >= toMins(d?.sunrise || '07:00') && t.mins < toMins(d?.sunset || '18:00') ? 'light' : 'dark';
}

// --- drawing
let lastBody = '', drawnDialog = null;
function draw() {
  if (!D.s) return;
  if (down) { waiting = true; return; }
  waiting = false;
  if (drawnDialog && drawnDialog !== S.dialog) { drawnDialog.gone?.(); }
  if (S.screen === 'devices' !== house.showing) S.screen === 'devices' ? house.show() : house.hide();
  if (S.game && S.screen !== 'games') closeGame();
  const t = now(), dark = isNight(t), home = S.screen === 'home', full = S.screen === 'full';
  document.documentElement.dataset.theme = theme(t);
  document.documentElement.classList.toggle('no-mouse', D.s.hide_mouse);
  D.want('slides', 'photos', 'photos'); D.want('week', `events?start=${t.date}&days=7`, 'events');
  D.want('lists', 'lists', 'lists'); D.want('chores', 'chores', 'chores'); D.want('meals', `meals?start=${t.date}`, 'meals');
  night.hidden = !dark;
  photoBox.className = full ? 'full' : !home ? 'away' : small.on ? 'wide' : '';
  rail.hidden = full;
  show.fade = D.s.crossfade; show.seconds = D.s.seconds;
  show.run(!dark && (home || full) && !S.paused);
  if (dark) {
    closeGame();
    S.dialog?.gone?.(); S.dialog = null; house.hide(); if (S.screen === 'devices') S.screen = 'home';
    const [a] = clock(t.time), k = t.mins % 10; // drifts a little so it never marks the screen
    night.replaceChildren(h('span', { class: 'big' }, a), h('span', { class: 'day' }, longDay(t.date)));
    night.style.transform = `translate(${(k - 5) * 8}px, ${((k * 3) % 10 - 5) * 8}px)`;
    body.replaceChildren(); layer.replaceChildren(); drawnDialog = null;
    return;
  }
  const keep = {};
  if (lastBody === S.screen) body.querySelectorAll('[data-keep]').forEach((e) => { keep[e.dataset.keep] = [e.scrollTop, e.scrollLeft]; });
  body.className = 'scr-' + S.screen;
  body.replaceChildren(...[{ home: homeView, full: fullView, week: weekView, month: monthView, lists: listsView, chores: choresView, meals: mealsView, games: gamesView, devices: (t2) => [head(t2, 'Devices', ''), h('div', { class: 'house', 'data-keep': 'house' }, house.view())] }[S.screen](t)].flat());
  body.querySelectorAll('[data-keep]').forEach((e) => { [e.scrollTop, e.scrollLeft] = keep[e.dataset.keep] || [0, 0]; });
  lastBody = S.screen;
  drawRail();
  if (S.dialog !== drawnDialog || S.dialog?.live) { layer.replaceChildren(...(S.dialog ? [S.dialog.view(t)] : [])); drawnDialog = S.dialog; }
}
const redraw = () => { if (drawnDialog && drawnDialog !== S.dialog) drawnDialog.gone?.(); drawnDialog = null; draw(); };

function drawRail() {
  const light = document.documentElement.dataset.theme === 'light';
  const b = (ic, label, on, act) => h('button', { onclick: act, 'aria-current': on ? 'page' : null }, icon(ic, 32), label);
  rail.replaceChildren(...[
    b('home', 'Home', S.screen === 'home', go('home')), b('cal', 'Calendar', S.screen === 'week' || S.screen === 'month', go('week')), b('star', 'Chores', S.screen === 'chores', go('chores')),
    b('list', 'Lists', S.screen === 'lists', go('lists')), b('meal', 'Meals', S.screen === 'meals', go('meals')), D.s.devices && b('bulb', 'Devices', S.screen === 'devices', go('devices')), b('game', 'Games', S.screen === 'games', go('games')), h('i', { class: 'grow' }),
    b(light ? 'moon' : 'sun', light ? 'Dark' : 'Light', false, () => setting({ theme: light ? 'dark' : 'light' })), b('more', 'Display', false, () => dialog({ view: displayMenu, live: true }))].filter(Boolean));
}
async function setting(o) { Object.assign(D.s, o); redraw(); await tryPost('settings', o); }
async function tryPost(path, data) { try { await api(path, data); D.check(); return true; } catch (e) { note(e.message); return false; } }
function note(text) { const n = h('div', { id: 'note', role: 'alert' }, text); document.getElementById('note')?.remove(); stage.append(n); setTimeout(() => n.remove(), 4000); }

// --- small parts
const clockText = (t) => clock(t.time)[0];
const temp = (n) => `${n}°`;
const calOf = (e) => D.s.calendars.find((c) => c.key === e.cal) || { color: '#C6C1CF', name: '' };
const past = (e) => !e.all_day && e.end_ms && e.end_ms < nowMs();
const chip = (label, on, act, color) => h('button', { class: 'chip', 'aria-pressed': String(!!on), onclick: act, color }, color && h('i', { class: 'dot' }), label);
const tickBox = (done) => h('span', { class: 'box' + (done ? ' on' : '') }, done && icon('check', 24, 3.6));
const tick = (name, done, act, color, extra) => h('button', { class: 'tick' + (done ? ' done' : ''), 'aria-pressed': String(done), onclick: act, color }, tickBox(done), h('span', { class: 'name' }, name), extra && h('span', { class: 'extra' }, extra));
const primary = (label, act, ic = 'plus') => h('button', { class: 'primary', onclick: act }, ic && icon(ic, 26, 3), label);
const quiet = (label, act) => h('button', { class: 'quiet', onclick: act }, label);
const round = (label, ic, act, cls = '') => h('button', { class: 'round ' + cls, 'aria-label': label, onclick: act }, icon(ic, 26, 2.8));
function head(t, title, sub, ...acts) {
  const w = D.s.weather?.now;
  return h('header', null, h('h1', null, title), h('span', { class: 'sub' }, sub), acts, h('div', { class: 'corner' }, w && sky(w, 44), w && h('span', { class: 'deg' }, temp(w.temp)), h('span', { class: 'time' }, clockText(t))));
}
const line = (e) => (isBar(e) ? h('div', { class: 'bar', color: calOf(e).color }, e.title) : h('div', { class: 'line' + (past(e) ? ' past' : ''), color: calOf(e).color }, h('i', { class: 'dot' }), h('span', { class: 'name' }, e.title), h('span', { class: 'at' }, evTime(e))));

// --- home
function homeView(t) {
  const w = D.s.weather, today = w?.days[t.date], [a, b] = clock(t.time), week = D.live.week.value;
  const chores = D.live.chores.value?.chores || [], buy = D.live.lists.value?.[0], dinner = D.live.meals.value?.days[t.date]?.dinner;
  const tile = (ic, label, big, act) => h('button', { class: 'tile', onclick: act }, h('span', { class: 'top' }, icon(ic, 20, 2.4), label), h('span', { class: 'val' }, big));
  const late = Date.now() - D.ok > 120000;
  const days = Array.from({ length: 7 }, (_, i) => plus(t.date, i)).map((day, i) => {
    let list = week?.[day] || []; const max = i ? 2 : 4;
    if (!i && list.length > max) list = list.filter((e) => !past(e)); // finished events make way first
    const d = w?.days[day];
    return h('div', { class: 'day' + (i ? '' : ' today') }, h('div', { class: 'when' }, h('b', null, shortDay(day, t.date)), i && d ? h('span', null, `${temp(d.hi)} ${temp(d.lo)}`) : null),
      h('div', { class: 'what' }, list.slice(0, max).map(line), list.length > max && h('div', { class: 'more' }, `+${list.length - max} more`), week && !list.length && h('div', { class: 'none' }, i || !week[day]?.length ? 'Nothing planned' : 'All done for today')));
  });
  return [
    h('div', { class: 'photo-touch' + (small.on ? ' wide' : '') }, h('button', { class: 'cover', 'aria-label': S.paused ? 'Play photos' : 'Pause photos', onclick: () => { S.paused = !S.paused; draw(); } }),
      S.paused && [h('button', { class: 'glass prev', 'aria-label': 'Previous photo', onclick: () => show.step(-1) }, icon('left', 38, 2.6)), h('button', { class: 'glass next', 'aria-label': 'Next photo', onclick: () => show.step(1) }, icon('right', 38, 2.6)),
        h('div', { class: 'glass-row' }, h('button', { class: 'glass wide', onclick: () => { S.paused = false; draw(); } }, icon('play', 28, 2.4), 'Play'), h('button', { class: 'glass wide', onclick: go('full') }, icon('full', 28, 2.4), 'Full screen'))],
      h('button', { class: 'glass fold', 'aria-label': small.on ? 'Show calendar' : 'Hide calendar', onclick: () => { small.on = !small.on; draw(); } }, icon(small.on ? 'left' : 'right', 34, 2.6))),
    small.on ? !S.paused && ambient(t) : h('section', { class: 'panel', 'aria-label': 'Today and this week' },
      h('div', { class: 'now' }, h('div', { class: 'clock' }, h('span', null, a), h('small', null, b)), w?.now && h('div', { class: 'wx' }, sky(w.now), h('span', null, temp(w.now.temp)))),
      h('div', { class: 'date' }, h('h1', null, longDay(t.date)), late ? h('span', null, 'Offline') : today && h('span', null, `${temp(today.hi)} / ${temp(today.lo)}`)),
      h('div', { class: 'days' }, days),
      h('div', { class: 'tiles' }, tile('meal', 'Dinner', dinner || 'Not set', go('meals')), tile('star', 'Chores', `${chores.filter((c) => c.done).length} of ${chores.length}`, go('chores')), tile('list', buy?.name || 'List', String((buy?.items || []).filter((i) => !i.done).length), go('lists')))),
  ].filter(Boolean);
}
// The clock over full-size photos: no box, just the time, the date and the weather.
function ambient(t) {
  const w = D.s.weather?.now, d = D.s.weather?.days[t.date];
  return h('div', { class: 'ambient' }, h('div', { class: 'time' }, clockText(t)), h('div', { class: 'on-day' }, longDay(t.date)),
    (w || d) && h('div', { class: 'outside' }, w && [sky(w, 60), h('span', { class: 'deg' }, temp(w.temp)), h('span', null, SKY[w.kind])], d && h('span', { class: 'range' }, `${temp(d.hi)} / ${temp(d.lo)}`)));
}
const fullView = (t) => [h('button', { class: 'cover', 'aria-label': 'Back to home', onclick: go('home') }), ambient(t)];

// --- calendar
const sunday = (day) => plus(day, -weekday(day)); // a week always runs Sunday to Saturday
function calHead(t, title, move) {
  const any = D.s.calendars.some((c) => c.edit), week = S.screen === 'week', here = week ? S.from === sunday(t.date) : S.month === t.date.slice(0, 8) + '01';
  return [head(t, title, '', h('div', { class: 'arrows' }, chip('Today', here, () => { if (week) S.from = sunday(t.date); else S.month = null; draw(); }), round('Earlier', 'left', () => move(-1)), round('Later', 'right', () => move(1))),
    h('div', { class: 'seg' }, chip('Week', S.screen === 'week', go('week')), chip('Month', S.screen === 'month', () => { S.month = null; go('month')(); })), any && primary('Add event', () => guard(() => eventSheet(null, week && !here ? S.from : t.date)))),
  h('div', { class: 'filters' }, D.s.calendars.map((c) => chip(c.name, !S.off.has(c.name), () => { S.off.has(c.name) ? S.off.delete(c.name) : S.off.add(c.name); localStorage.setItem('hidden', JSON.stringify([...S.off])); draw(); }, c.color)))];
}
const visible = (list) => (list || []).filter((e) => !S.off.has(calOf(e).name));
function weekView(t) {
  if (!S.from || S.from < '2000') S.from = sunday(t.date);
  const data = D.want('events', `events?start=${S.from}&days=7`, 'events');
  const meals = D.want('weekmeals', `meals?start=${S.from}`, 'meals'), last = plus(S.from, 6);
  const title = S.from === sunday(t.date) ? 'This week' : `${say(S.from, { month: 'short', day: 'numeric' })} to ${say(last, { month: 'short', day: 'numeric' })}`;
  return [...calHead(t, title, (n) => { S.from = plus(S.from, n * 7); draw(); }),
    h('div', { class: 'cols' }, Array.from({ length: 7 }, (_, i) => plus(S.from, i)).map((day) => {
      const w = D.s.weather?.days[day], dinner = meals?.days[day]?.dinner;
      return h('section', { class: day === t.date ? 'today' : '' }, h('div', { class: 'top' }, h('h2', null, shortDay(day, t.date)), w && h('span', null, `${temp(w.hi)} ${temp(w.lo)}`)),
        h('div', { class: 'evs', 'data-keep': day }, visible(data?.[day]).map((e) => h('button', { class: isBar(e) ? 'ev allday' : 'ev', color: calOf(e).color, onclick: () => openEvent(e, day) }, h('span', { class: 'name' }, e.title), !isBar(e) && h('span', { class: 'at' }, h('i', { class: 'dot' }), evTime(e))))),
        dinner && h('div', { class: 'dinner' }, icon('meal', 20, 2.4), h('span', null, dinner)));
    }))];
}
function monthView(t) {
  if (!S.month) S.month = t.date.slice(0, 8) + '01';
  const start = plus(S.month, -weekday(S.month)), len = new Date(Date.UTC(+S.month.slice(0, 4), +S.month.slice(5, 7), 0)).getUTCDate(), rows = Math.ceil((weekday(S.month) + len) / 7);
  const data = D.want('events', `events?start=${start}&days=${rows * 7}`, 'events'), max = rows > 5 ? 2 : 3;
  const move = (n) => { S.month = n > 0 ? plus(S.month, len) : plus(S.month, -1).slice(0, 8) + '01'; draw(); };
  const grid = h('div', { class: 'month r' + rows }, Array.from({ length: rows * 7 }, (_, i) => plus(start, i)).map((day) => {
    const list = visible(data?.[day]), some = list.length > max ? list.slice(0, max - 1) : list;
    return h('button', { class: (day.slice(0, 7) !== S.month.slice(0, 7) ? 'out ' : '') + (day < t.date ? 'past ' : '') + (day === t.date ? 'today' : ''), 'aria-label': longDay(day), onclick: () => { S.from = sunday(day); S.screen = 'week'; draw(); } },
      h('span', { class: 'num' }, String(+day.slice(8))), some.map((e) => h('span', { class: 'bar', color: calOf(e).color }, e.title)), list.length > max && h('span', { class: 'bar more' }, `+${list.length - max + 1} more`));
  }));
  return [...calHead(t, say(S.month, { month: 'long', year: 'numeric' }), move), h('div', { class: 'names' }, Array.from({ length: 7 }, (_, i) => h('span', null, say(plus(start, i), { weekday: 'long' })))), grid];
}
function openEvent(e, day) {
  if (e.editable) return guard(() => eventSheet(e));
  dialog({ view: () => box('info', calOf(e).name, h('h2', { class: 'title' }, e.title), h('p', null, longDay(day)), h('p', null, isBar(e) ? 'All day' : [e.from && when(e.from), e.until && when(e.until)].filter(Boolean).join(' to ')), e.location && h('p', null, e.location), h('p', { class: 'soft' }, 'View only here. Change it in its own calendar app.')) });
}

// --- games: each runs in a sandboxed frame of its own, outside the parts that are redrawn every minute
const GAMES = [['fruit', 'Fruit slice', '1 or 2 players', '#0B6E74'], ['memory', 'Memory match', '1 to 4 players', '#7A3FA0'], ['pop', 'Balloon pop', 'Little kids', '#1778C8'], ['hockey', 'Air hockey', '1 or 2 players', '#C92F26'],
  ['four', 'Four in a row', '1 or 2 players', '#17353A'], ['pool', 'Pool', '1 or 2 players', '#0F6B4D'], ['chess', 'Chess', '1 or 2 players', '#2D4A35'], ['2048', '2048', '1 player', '#8A6D4F']];
const gamesView = (t) => [head(t, 'Games', ''), h('div', { class: 'games' }, GAMES.map(([id, name, who, color]) => h('button', { color, onclick: () => openGame(id, name) }, h('img', { src: `/games/art/${id}.svg`, alt: '' }), h('b', null, name), h('span', null, who))))];
function openGame(id, name) {
  const f = document.createElement('iframe');
  f.setAttribute('sandbox', 'allow-scripts'); f.title = name; f.name = localStorage.getItem('game-' + id) || '{}'; f.src = id === '2048' ? '/games/2048/index.html' : `/games/${id}.html`;
  S.game = id; arena.replaceChildren(f, h('button', { class: 'leave', onclick: () => { closeGame(); draw(); } }, icon('left', 26, 2.8), 'All games')); arena.hidden = false; f.focus();
}
function closeGame() { S.game = null; arena.hidden = true; arena.replaceChildren(); }
addEventListener('message', (e) => {
  if (!S.game || e.source !== arena.querySelector('iframe')?.contentWindow) return;
  S.touched = Date.now();
  if (typeof e.data?.save === 'string' && e.data.save.length < 20000) localStorage.setItem('game-' + S.game, e.data.save);
});

// --- lists
function listsView(t) {
  const lists = D.live.lists.value || [], [main, ...side] = lists;
  if (!main) return [head(t, 'Lists', '', primary('Add list', listSheet))];
  const row = (i, color) => tick(i.name, !!i.done, () => { i.done = i.done ? 0 : 1; draw(); tryPost('lists/item/' + i.id, { done: !!i.done }); }, color, i.qty);
  const groups = [...new Set(main.items.map((i) => i.section))].map((n) => ({ n, items: main.items.filter((i) => i.section === n) }));
  const cols = [[], []], size = [0, 0], half = main.items.length / 2 + groups.length;
  for (const g of groups) { const c = size[0] && size[0] + g.items.length / 2 >= half * 0.8 ? 1 : 0; cols[size[1] ? 1 : c].push(g); size[size[1] ? 1 : c] += g.items.length + 1; }
  const colors = ['#74B9F5', '#F2C14E', '#7FD1AE', '#B79CF2'], left = main.items.filter((i) => !i.done).length;
  return [head(t, 'Lists', 'Also on any phone at home', lists.some((l) => l.items.some((i) => i.done)) && quiet('Clear checked', () => tryPost('lists/clear', {})), quiet('Add list', listSheet), primary('Add item', () => itemSheet(main.name))),
    h('div', { class: 'lists' }, h('section', { class: 'main', 'data-keep': 'main' }, h('div', { class: 'top' }, h('h2', null, main.name), h('span', null, `${left} to buy`)), main.items.length ? h('div', { class: 'two' }, cols.map((c) => h('div', null, c.map((g) => h('div', { class: 'group' }, h('h3', null, g.n), g.items.map((i) => row(i, '#E0735D'))))))) : h('p', { class: 'soft' }, 'Nothing here yet.')),
      side.length > 0 && h('div', { class: 'side', 'data-keep': '#side' }, side.map((l, n) => h('section', { 'data-keep': l.name }, h('div', { class: 'top' }, h('h2', { class: 'name' }, l.name), h('div', { class: 'arrows' }, l.added && round('Remove the list ' + l.name, 'x', () => confirm(`Remove the list “${l.name}”?`, 'Everything on it goes too.', 'Remove', () => tryPost('lists/remove', { name: l.name })), 'small'), round('Add to ' + l.name, 'plus', () => itemSheet(l.name), 'small'))), l.items.map((i) => row(i, colors[n % 4])), !l.items.length && h('p', { class: 'soft' }, 'Nothing here yet.')))))];
}

// --- chores
function choresView(t) {
  const c = D.live.chores.value || { chores: [], stars: {} }, done = c.chores.filter((x) => x.done).length;
  if (!D.s.people.length) return [head(t, 'Chores', '', primary('Add person', personSheet)), h('p', { class: 'empty' }, 'Add a person to start their chore list.')];
  return [head(t, 'Chores', S.removing ? 'Tap what you want to remove' : `${done} of ${c.chores.length} done today`, (c.chores.length > 0 || D.s.people.some((p) => p.added)) && quiet(S.removing ? 'Finish' : 'Remove', () => { S.removing = !S.removing; draw(); }), quiet('Add person', personSheet), primary('Add chore', () => choreSheet())),
    h('div', { class: 'people' + (S.removing ? ' removing' : ''), 'data-keep': '#people' }, D.s.people.map((p) => {
      const mine = c.chores.filter((x) => x.who === p.name), stars = c.stars[p.name] || 0;
      return h('section', { color: p.color }, h('div', { class: 'top' }, h('h2', null, p.name), h('span', null, `${mine.filter((x) => x.done).length} of ${mine.length}`)),
        h('div', { class: 'jobs', 'data-keep': p.name }, ['Morning', 'Afternoon', 'Evening'].map((part) => { const xs = mine.filter((x) => x.part === part); return xs.length > 0 && h('div', { class: 'group' }, h('h3', null, part), xs.map((x) => tick(x.name, x.done, () => (S.removing ? confirm(`Remove “${x.name}” for ${p.name}?`, 'Stars already earned stay.', 'Remove', () => tryPost(`chores/${x.id}/remove`, {})) : tickChore(x)), p.color))); }), !mine.length && h('p', { class: 'soft' }, 'No chores today.'),
          S.removing && p.added && quiet('Remove ' + p.name, () => confirm(`Remove ${p.name}?`, 'Their chore list goes too.', 'Remove', () => tryPost('people/remove', { name: p.name })))),
        p.goal > 0 && h('div', { class: 'stars' }, h('div', { class: 'count' }, icon('star', 40), String(stars), h('small', null, `of ${p.goal} stars`)), meter(stars / p.goal), stars >= p.goal ? h('button', { class: 'primary', onclick: () => confirm(`Use ${p.goal} stars?`, `${p.name}’s reward: ${p.reward || 'a treat'}.`, 'Use stars', () => tryPost('stars/use', { who: p.name })) }, 'Use stars for reward') : h('div', null, p.reward && `Reward: ${p.reward}`)));
    }))];
}
function meter(part) { const i = h('i'); i.style.width = Math.min(100, part * 100) + '%'; return h('div', { class: 'meter' }, i); }
function tickChore(x) { x.done = !x.done; const s = D.live.chores.value.stars; if (x.who in s) s[x.who] += x.done ? 1 : -1; draw(); tryPost('chores/' + x.id, { done: x.done }); }

// --- meals
const SLOTS = [['breakfast', 'Breakfast'], ['lunch', 'Lunch'], ['dinner', 'Dinner']];
function mealsView(t) {
  const m = D.live.meals.value, days = Array.from({ length: 7 }, (_, i) => plus(t.date, i));
  const week = [...new Set(days.flatMap((d) => m?.dishes[m.days[d]?.dinner] || []))];
  return [head(t, 'Meals', `${say(days[0], { month: 'long', day: 'numeric' })} to ${say(days[6], { month: 'long', day: 'numeric' })}`, week.length > 0 && primary('Add dinners to groceries', async () => { if (await tryPost('lists/add', { list: D.s.lists[0], items: week })) note('Added to ' + D.s.lists[0] + '.'); })),
    h('div', { class: 'meals' }, h('span'), days.map((d) => h('h2', null, shortDay(d, t.date))), SLOTS.map(([slot, label]) => [h('div', { class: 'label' }, label), days.map((d) => { const name = m?.days[d]?.[slot]; return h('button', { class: slot + (d === t.date ? ' today' : '') + (name ? '' : ' open'), 'aria-label': `${label}, ${shortDay(d, t.date)}: ${name || 'not set'}`, onclick: () => (name ? mealBox(d, slot, name) : mealSheet(d, slot, '')) }, name || icon('plus', 26, 2.4)); })]))];
}
function mealBox(day, slot, name) {
  const skip = new Set();
  dialog({ view: (t) => {
    const items = D.live.meals.value.dishes[name] || [];
    return box('meal', `${shortDay(day, t.date)}, ${slot}`, h('h2', { class: 'title' }, name), items.length ? h('div', { class: 'ingr' }, items.map((i) => tick(i, !skip.has(i), () => { skip.has(i) ? skip.delete(i) : skip.add(i); redraw(); }, '#F4907C'))) : h('p', { class: 'soft' }, 'No ingredients saved yet. Add them once and they stay with this meal.'),
      h('div', { class: 'acts' }, items.length > 0 && primary('Add checked to groceries', async () => { const list = items.filter((i) => !skip.has(i)); if (list.length && await tryPost('lists/add', { list: D.s.lists[0], items: list })) go('lists')(); }, null), quiet(items.length ? 'Edit ingredients' : 'Add ingredients', () => ingredientSheet(day, slot, name, items)), quiet('Change meal', () => mealSheet(day, slot, name))));
  } });
}

// --- dialogs
const box = (cls, small, ...kids) => h('div', { class: 'scrim', onclick: (e) => { if (e.target === e.currentTarget) close(); } }, h('div', { class: 'dialog ' + cls, role: 'dialog', 'aria-label': small }, h('div', { class: 'bar-top' }, h('span', null, small), round('Close', 'x', close)), kids));
function confirm(title, text, ok, act) { dialog({ view: () => box('info', '', h('h2', { class: 'title' }, title), h('p', null, text), h('div', { class: 'acts' }, primary(ok, () => { close(); act(); }, null), quiet('Cancel', close))) }); }
function guard(then) {
  if (!D.s.pin_set) return note('Set FRAME_PIN in .env first.');
  if (D.s.unlocked * 1000 > Date.now() - D.ok + 3000) return then();
  pinPad(then);
}
function pinPad(then) {
  let pin = '', err = '', busy = false;
  const press = async (k) => {
    if (busy) return;
    err = ''; pin = k === 'del' ? pin.slice(0, -1) : (pin + k).slice(0, 4);
    if (pin.length === 4) { busy = true; redraw(); try { await api('pin', { pin }); D.s.unlocked = 300; D.ok = Date.now(); S.dialog = null; then(); return; } catch (e) { err = e.message; } pin = ''; busy = false; }
    redraw();
  };
  dialog({ keys: (e) => (/^\d$/.test(e.key) ? press(e.key) : e.key === 'Backspace' && press('del')), view: () => box('pin', '', h('h2', null, 'Enter the PIN'), h('p', { class: err ? 'err' : 'soft', role: 'status' }, err || 'Unlocks calendar changes and locked cameras for 5 minutes.'), h('div', { class: 'dots' }, [0, 1, 2, 3].map((i) => h('i', { class: i < pin.length ? 'on' : '' }))),
    h('div', { class: 'pad' }, ['1', '2', '3', '4', '5', '6', '7', '8', '9', '', '0', 'del'].map((k) => (k ? h('button', { class: k === 'del' ? 'plain' : '', 'aria-label': k === 'del' ? 'Delete' : k, onclick: () => press(k) }, k === 'del' ? '⌫' : k) : h('span'))))) });
}
addEventListener('keydown', (e) => S.dialog?.keys?.(e));

// One sheet for everything that needs typing. Rows redraw on a tap; the text box is left alone.
function sheet({ title, hint, ok, value = '', rows, save, free }) {
  const input = h('input', { type: 'text', inputmode: 'none', placeholder: hint, 'aria-label': hint, value, maxlength: free ? 600 : 120, autocomplete: 'off', onkeydown: (e) => { if (e.key === 'Enter') submit(); } });
  const err = h('p', { class: 'err', role: 'status' }), rowBox = h('div', { class: 'rows' }), send = h('button', { class: 'primary send', onclick: () => submit() }, ok);
  const fill = () => rowBox.replaceChildren(...rows(fill, input).filter(Boolean).map(([label, ...opts]) => h('div', { class: 'row' }, h('span', null, label), h('div', null, opts))));
  const submit = async () => {
    if (send.disabled) return;
    if (!input.value.trim() && !free) { err.textContent = 'Type a name first.'; return; }
    send.disabled = true; err.textContent = '';
    try { await save(input.value.trim(), input); D.check(); } catch (e) { if (e.status === 401) { const me = S.dialog; pinPad(() => { S.dialog = me; send.disabled = false; redraw(); submit(); }); } else err.textContent = e.message; }
    send.disabled = false;
  };
  let shift = !value; const kb = h('div', { class: 'keys' });
  const type = (k) => { input.value = k === 'del' ? input.value.slice(0, -1) : (input.value + (shift ? k.toUpperCase() : k)).slice(0, input.maxLength); if (k !== 'del') setShift(free ? k === ' ' && /,\s*$/.test(input.value) : false); input.scrollLeft = 1e5; };
  const setShift = (on) => { shift = on; kb.classList.toggle('shift', on); };
  const key = (k, w = 2, label = k, name = label) => h('button', { class: `w${w}` + (label === k && /[a-z]/.test(k) ? ' letter' : ''), 'aria-label': name, onclick: () => type(k) }, label);
  kb.append(...['1234567890', 'qwertyuiop', 'asdfghjkl', 'zxcvbnm'].map((r, i) => h('div', null, i === 3 && h('button', { class: 'w3', onclick: () => setShift(!shift) }, 'Shift'), [...r].map((k) => key(k)), i === 3 && [key('’', 2, '’', 'Apostrophe'), key('del', 3, 'Delete')])), h('div', null, key(',', 2, ',', 'Comma'), key(' ', 14, 'Space'), key('-', 2, '-', 'Hyphen')));
  setShift(shift); fill();
  const el = h('div', { class: 'scrim' }, h('div', { class: 'dialog sheet', role: 'dialog', 'aria-label': title }, h('div', { class: 'bar-top' }, h('h2', null, title), round('Close', 'x', close)), h('div', { class: 'entry' }, input, send), err, rowBox, kb));
  dialog({ view: () => el });
  input.focus();
  return { setShift };
}
function eventSheet(e, start) {
  const t = now(), cals = D.s.calendars.filter((c) => c.edit);
  const f = e ? { cal: e.cal, date: e.date, time: e.time || '16:00', minutes: e.minutes, all: e.all_day, repeat: 'never' } : { cal: cals[0].key, date: start < t.date ? t.date : start, time: fromMins(Math.min(1380, Math.ceil((t.mins + 1) / 60) * 60)), minutes: 60, all: false, repeat: 'never' };
  let base = f.date < t.date ? f.date : f.date > plus(t.date, 6) ? f.date : t.date;
  sheet({ title: e ? (e.repeats ? 'Change this day only' : 'Change event') : 'Add event', hint: 'What’s happening?', ok: 'Save', value: e?.title || '',
    rows: (again) => {
      const set = (o) => () => { Object.assign(f, o); again(); }, step = (n) => () => { f.time = fromMins((toMins(f.time) + n + 1440) % 1440); f.all = false; if (f.minutes >= 1440 && f.minutes % 1440 === 0) f.minutes = 60; again(); };
      const lens = f.all ? [1, 2, 3, 7].map((n) => [n * 1440, n === 1 ? '1 day' : n + ' days']) : [30, 60, 120, 180].map((n) => [n, lengthText(n)]);
      if (!lens.some(([n]) => n === f.minutes)) lens.unshift([f.minutes, f.all ? `${f.minutes / 1440} days` : lengthText(f.minutes)]);
      return [['Calendar', ...(e?.repeats ? cals.filter((c) => c.key === e.cal) : cals).map((c) => chip(c.name, f.cal === c.key, set({ cal: c.key }), c.color))],
        ['Day', round('Earlier days', 'left', () => { base = plus(base, -7); again(); }, 'small'), ...Array.from({ length: 7 }, (_, i) => plus(base, i)).map((d) => chip(dayChip(d, t), f.date === d, set({ date: d }))), round('Later days', 'right', () => { base = plus(base, 7); again(); }, 'small')],
        ['Time', chip('All day', f.all, () => { f.all = !f.all; f.minutes = f.all ? 1440 : 60; again(); }), chip('− 1 hour', false, step(-60)), chip('− 15 min', false, step(-15)), chip(when(f.time), !f.all, () => { if (f.all) { f.all = false; f.minutes = 60; again(); } }), chip('+ 15 min', false, step(15)), chip('+ 1 hour', false, step(60))],
        ['Length', ...lens.map(([n, l]) => chip(l, f.minutes === n, set({ minutes: n })))],
        !e && ['Repeat', ...[['never', 'Never'], ['daily', 'Every day'], ['weekly', 'Every week'], ['monthly', 'Every month']].map(([k, l]) => chip(l, f.repeat === k, set({ repeat: k })))]];
    },
    save: async (title) => { await api(e ? 'calendar/change' : 'calendar/add', { id: e?.id, repeats: e?.repeats, cal: f.cal, title, date: f.date, time: f.all ? null : f.time, minutes: f.minutes, all_day: f.all, repeat: f.repeat }); close(); } });
}
const dayChip = (d, t) => (d === t.date ? 'Today' : `${say(d, { weekday: 'short' })} ${d.slice(0, 7) === t.date.slice(0, 7) ? '' : say(d, { month: 'short' }) + ' '}${+d.slice(8)}`);
function itemSheet(list) {
  let ui;
  ui = sheet({ title: 'Add to a list', hint: 'What do you need?', ok: 'Add',
    rows: (again, input) => { const l = (D.live.lists.value || []).find((x) => x.name === list); return [['List', ...D.s.lists.map((n) => chip(n, n === list, () => { list = n; again(); }))], l?.often.length > 0 && ['Often', ...l.often.map((o) => chip(o, false, () => { input.value = o; }))]]; },
    save: async (v, input) => { await api('lists/add', { list, items: [v] }); input.value = ''; ui.setShift(true); note(`Added ${v}.`); } });
}
function listSheet() {
  sheet({ title: 'Add list', hint: 'What is this list for?', ok: 'Save', rows: () => [], save: async (name) => { await api('lists/new', { name }); close(); } });
}
function personSheet() {
  let stars = 0;
  sheet({ title: 'Add person', hint: 'Name', ok: 'Save', rows: (again) => [['Reward', ...[0, 10, 15, 20, 30].map((n) => chip(n ? `${n} stars` : 'None', stars === n, () => { stars = n; again(); }))]],
    save: async (name) => { await api('people/new', { name, stars }); close(); } });
}
function choreSheet() {
  const f = { who: D.s.people[0].name, part: 'Morning', repeat: 'daily' };
  sheet({ title: 'Add chore', hint: 'What needs doing?', ok: 'Save',
    rows: (again) => { const set = (o) => () => { Object.assign(f, o); again(); }; return [['Who', ...D.s.people.map((p) => chip(p.name, f.who === p.name, set({ who: p.name }), p.color))], ['When', ...['Morning', 'Afternoon', 'Evening'].map((p) => chip(p, f.part === p, set({ part: p })))], ['Repeat', ...[['once', 'Just once'], ['daily', 'Every day'], ['weekdays', 'Weekdays'], ['weekly', 'Every week']].map(([k, l]) => chip(l, f.repeat === k, set({ repeat: k })))]]; },
    save: async (name) => { await api('chores/add', { ...f, name }); close(); } });
}
function mealSheet(day, slot, name) {
  const often = D.live.meals.value?.often || [];
  sheet({ title: `${shortDay(day, now().date)}, ${slot}`, hint: 'What are you having?', ok: 'Save', value: name,
    rows: (_, input) => [often.length > 0 && ['Often', ...often.map((o) => chip(o, false, () => { input.value = o; }))], name && ['', chip('Remove this meal', false, async () => { close(); tryPost('meals', { day, slot, name: '' }); })]],
    save: async (v) => { await api('meals', { day, slot, name: v }); close(); } });
}
function ingredientSheet(day, slot, name, items) {
  sheet({ title: `Ingredients for ${name}`, hint: 'Separate with commas', ok: 'Save', value: items.join(', ') + (items.length ? ', ' : ''), free: true, rows: () => [],
    save: async (v) => { const list = v.split(',').map((x) => x.trim()).filter(Boolean); await api('meals/ingredients', { name, items: list }); D.live.meals.value.dishes[name] = list; mealBox(day, slot, name); } });
}
function displayMenu() {
  const s = D.s, sec = (l, ...k) => h('div', null, h('h3', null, l), k);
  return h('div', { class: 'scrim light', onclick: (e) => { if (e.target === e.currentTarget) close(); } }, h('div', { class: 'dialog display', role: 'dialog', 'aria-label': 'Display' }, h('div', { class: 'bar-top' }, h('h2', null, 'Display'), round('Close', 'x', close)),
    sec('Light or dark', h('div', { class: 'opts' }, [['auto', 'Auto, by sunset'], ['light', 'Light'], ['dark', 'Dark']].map(([k, l]) => chip(l, s.theme === k, () => setting({ theme: k }))))),
    sec('Change photo every', h('div', { class: 'opts' }, [[15, '15 sec'], [30, '30 sec'], [60, '1 min'], [300, '5 min']].map(([k, l]) => chip(l, s.seconds === k, () => setting({ seconds: k }))))),
    sec('Photo order', h('div', { class: 'opts' }, [['mixed', 'Mixed'], ['recent', 'Mostly recent'], ['newest', 'Newest'], ['oldest', 'Oldest']].map(([k, l]) => chip(l, s.order === k, () => { if (s.order !== k) { show.fresh = true; setting({ order: k }); } })))),
    h('div', { class: 'opts wide' }, h('button', { onclick: go('full') }, icon('full', 28), 'Full-screen photos'), h('button', { onclick: () => { S.nightNow = true; draw(); } }, icon('moon', 28), 'Night mode now')),
    sec('Last updated', s.sync.map((x) => h('div', { class: 'sync' }, h('span', null, x.name), h('span', { class: x.error ? 'err' : '' }, x.error && x.fetched ? 'Not since ' + ago(x.fetched) : x.fetched ? ago(x.fetched) : x.error ? 'Not working yet' : 'Waiting'), x.error && h('small', null, x.error))), s.demo && h('p', { class: 'soft' }, 'Showing sample data.'))));
}

// --- doorbell and movement
let heard = null;
async function listen() {
  let wait = 2000;
  if (D.s?.alerts) {
    try {
      const a = await api('home/alert');
      if (a && a.n !== heard) { heard = a.n; ring(a); }
    } catch { wait = 5000; }
  }
  setTimeout(listen, wait);
}
function ring(a) {
  if (isNight(now()) && !a.night) return;
  if (a.sound) chime();
  if (S.dialog) return note(a.name); // never close something that is being typed
  S.nightNow = false; S.touched = Date.now();
  if (a.camera) house.watch({ id: a.camera, name: a.name });
  else dialog({ view: () => box('info', '', h('h2', { class: 'title ringing' }, icon('bell', 48), a.name), h('div', { class: 'acts' }, primary('OK', close, null))) });
}
function chime() {
  try {
    const c = new AudioContext();
    [[0, 659], [0.45, 523]].forEach(([at, hz]) => { const o = c.createOscillator(), g = c.createGain(); o.frequency.value = hz; g.gain.setValueAtTime(0.4, c.currentTime + at); g.gain.exponentialRampToValueAtTime(0.001, c.currentTime + at + 1.2); o.connect(g).connect(c.destination); o.start(c.currentTime + at); o.stop(c.currentTime + at + 1.3); });
    setTimeout(() => c.close(), 3000);
  } catch { /* no sound on this screen */ }
}

// --- once a second: a cheap look at the clock; everything else only when the minute changes
setInterval(() => {
  if (!D.s) return;
  const t = now(), idle = Date.now() - S.touched;
  if ((S.screen !== 'home' && S.screen !== 'full' || S.dialog || S.paused) && idle > (S.game ? Math.max(10, D.s.idle) : D.s.idle) * 60000 && !(S.dialog?.stay > Date.now())) { S.screen = 'home'; S.dialog = null; S.paused = false; S.removing = false; draw(); }
  if (t.time !== minute) { minute = t.time; draw(); }
}, 1000);
D.start(); listen();
