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
    s.home.devices.length > 0 && h('table', null, s.home.devices.map((d) => h('tr', null, h('td', null, d.name + (d.used ? ' (added)' : '')), h('td', null, h('code', null, `- {id: ${d.id}, name: "${d.name.replace(/["\\\\]/g, '')}"}`))))));
  if (!s.accounts.length) return draw(h('section', null, h('h2', null, 'Google calendars'), h('p', null, 'None in config.yaml yet. Add a calendar with type: google, then restart.')), devices);
  if (!s.ready) return draw(h('section', null, h('h2', null, 'Google calendars'), h('p', null, 'Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env first, then start the frame again. The README has the steps.')), devices);
  draw(...s.accounts.map((a) => h('section', null, h('h2', null, `Google account: ${a.name}`), h('p', null, a.error || (a.signed_in ? 'Signed in. Put the ID of any calendar you want in config.yaml.' : 'Not signed in yet.')),
    a.calendars.length > 0 && h('table', null, a.calendars.map((c) => h('tr', null, h('td', null, c.name + (c.editable ? '' : ' (view only)')), h('td', null, h('code', null, c.id))))),
    h('button', { onclick: attempt(async () => step((await api('setup/begin', { account: a.name })).url, a.name)) }, a.signed_in ? 'Sign in again' : 'Sign in to Google'))), devices);
}
function step(url, name) {
  const address = h('input', { 'aria-label': 'Address from the browser', placeholder: 'http://127.0.0.1:…', autocomplete: 'off' });
  draw(h('section', null, h('h2', null, `Sign in as ${name}`), h('ol', null, h('li', null, 'Open Google’s sign-in and tick every calendar box.'), h('li', null, 'At the end your browser may say the page can’t be reached. That is expected.'), h('li', null, 'Copy the whole address from that page’s address bar and paste it here.')),
    h('a', { class: 'go', href: url, target: '_blank', rel: 'noopener' }, 'Open Google sign-in'), h('form', { onsubmit: attempt(async () => { await api('setup/finish', { address: address.value }); await list(); }) }, address, h('p'), h('button', { type: 'submit' }, 'Finish'))));
}
attempt(list)();
