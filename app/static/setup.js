// Signing in to Google. Opened from a computer or phone, not the wall screen.
import { h, api } from './common.js';
const main = document.querySelector('main');
document.documentElement.dataset.theme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
const err = h('p', { class: 'err', role: 'alert' });
const attempt = (fn) => async (e) => { e?.preventDefault(); err.textContent = ''; try { await fn(); } catch (x) { if (x.status === 401) return ask(); err.textContent = x.message; } };
const draw = (...kids) => main.replaceChildren(h('h1', null, 'Setup'), ...kids.filter(Boolean), err);
function ask() {
  const pin = h('input', { type: 'password', inputmode: 'numeric', maxlength: 4, 'aria-label': 'Calendar PIN', autocomplete: 'off' });
  draw(h('section', null, h('h2', null, 'Enter the calendar PIN'), h('form', { onsubmit: attempt(async () => { await api('pin', { pin: pin.value }); await list(); }) }, pin, h('p'), h('button', { type: 'submit' }, 'Continue'))));
  pin.focus();
}
async function list() {
  const s = await api('setup');
  const devices = s.home.on && h('section', null, h('h2', null, 'Home devices'), h('p', null, s.home.error || 'Copy the lines you want into config.yaml, under home_assistant, devices.'),
    s.home.devices.length > 0 && h('table', null, s.home.devices.map((d) => h('tr', null, h('td', null, d.name + (d.used ? ' (added)' : '')), h('td', null, h('code', null, `- {id: ${d.id}, name: "${d.name.replace(/["\\\\]/g, '')}"}`))))),
    s.home.alerts.length > 0 && [h('p', null, 'These can show an alert on the wall. Copy a line under home_assistant, alerts, and change the words in name to what the wall should say. Add camera: camera.… to show a camera too.'),
      h('table', null, s.home.alerts.map((d) => h('tr', null, h('td', null, d.name + (d.used ? ' (added)' : '')), h('td', null, h('code', null, `- {id: ${d.id}, name: "${d.name.replace(/["\\]/g, '')}"}`)))))]);
  if (s.demo) return draw(h('section', null, h('h2', null, 'Google calendars'), h('p', null, 'The frame is showing sample data. Set demo: false in config.yaml and restart it, then add your accounts here.')), devices);
  if (!s.ready) return draw(h('section', null, h('h2', null, 'Google calendars'), h('p', null, 'Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env first, then start the frame again. The README has the steps.')), devices);
  const nick = h('input', { 'aria-label': 'Nickname', placeholder: 'Nickname, such as Mom', maxlength: 30, autocomplete: 'off' });
  const add = h('section', null, h('h2', null, 'Add a Google account'), h('p', null, 'The nickname is what the frame shows beside this account’s events.'),
    h('form', { onsubmit: attempt(async () => { const name = nick.value.trim(); step((await api('setup/begin', { name })).url, name); }) }, nick, h('p'), h('button', { type: 'submit' }, 'Sign in to Google')));
  draw(...s.accounts.map((a) => h('section', null, h('h2', null, `Google account: ${a.name}`), h('p', null, a.error || (a.signed_in ? 'Signed in. ' + (a.added ? 'Its main calendar is on the frame. ' : '') + 'To show another calendar, copy its line into config.yaml, under calendars.' : 'Not signed in yet.')),
    a.calendars.length > 0 && h('table', null, a.calendars.map((c) => h('tr', null, h('td', null, c.name + (c.editable ? '' : ' (view only)')), h('td', null, h('code', null, `- {name: "${c.name.replace(/["\\]/g, '')}", type: google, account: ${a.account}, calendar_id: "${c.id}"}`))))),
    h('button', { onclick: attempt(async () => step((await api('setup/begin', { account: a.account })).url, a.name)) }, a.signed_in ? 'Sign in again' : 'Sign in to Google'),
    a.added && h('button', { class: 'plain', onclick: () => draw(h('section', null, h('h2', null, `Remove ${a.name} from the frame?`), h('p', null, 'Nothing in Google is changed. You can add the account again later.'),
      h('button', { onclick: attempt(async () => { await api('setup/remove', { account: a.account }); await list(); }) }, 'Remove'), h('button', { class: 'plain', onclick: attempt(list) }, 'Cancel'))) }, 'Remove'))), add, devices);
}
function step(url, name) {
  const address = h('input', { 'aria-label': 'Address from the browser', placeholder: 'http://127.0.0.1:…', autocomplete: 'off' });
  draw(h('section', null, h('h2', null, `Sign in as ${name}`), h('ol', null, h('li', null, 'Open Google’s sign-in and tick every calendar box.'), h('li', null, 'At the end your browser may say the page can’t be reached. That is expected.'), h('li', null, 'Copy the whole address from that page’s address bar and paste it here.')),
    h('a', { class: 'go', href: url, target: '_blank', rel: 'noopener' }, 'Open Google sign-in'), h('form', { onsubmit: attempt(async () => { await api('setup/finish', { address: address.value }); await list(); }) }, address, h('p'), h('button', { type: 'submit' }, 'Finish'))));
}
attempt(list)();
