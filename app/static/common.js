// Shared by the wall screen and the phone page. No framework, so it stays light on a small computer.
const SVG = 'http://www.w3.org/2000/svg';
export function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'color') { el.style.setProperty('--c', v); el.style.setProperty('--on', inkOn(v)); }
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  if (tag === 'button' && !el.hasAttribute('type')) el.type = 'button';
  el.append(...kids.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false));
  return el;
}
const inkOn = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return r * 0.299 + g * 0.587 + b * 0.114 > 130 ? '#1E1B24' : '#FFFFFF';
};
const PATHS = {
  home: 'M4 13L14 4l10 9v11h-7v-7h-6v7H4z', game: 'M9 8h10a6 6 0 0 1 6 6v4a4 4 0 0 1-7 2.600l-1.300-1.600h-5.400L10 20.600A4 4 0 0 1 3 18v-4a6 6 0 0 1 6-6zM9 11.500v5M6.500 14h5M18 12.500v.1M20.500 15.500v.1', cal: 'M3 6h22v19H3zM3 12h22M9 3v5M19 3v5', list: 'M3 7l2 2 4-4M3 16l2 2 4-4M13 7h12M13 16h12M13 24h12M5 24v.1',
  star: 'M14 3l3.4 7 7.6 1-5.6 5.3 1.4 7.7-6.8-3.7L7.200 24l1.400-7.700L3 11l7.600-1z', meal: 'M6 3v6a4 4 0 0 0 8 0V3M10 3v22M22 25V3q-4 4-4 12h4', more: 'M4 8h12M22 8h2M4 20h2M12 20h12M19 5v6M9 17v6',
  speaker: 'M4 11v6h4l6 5V6l-6 5zM18 10a6 6 0 0 1 0 8M21 6.500a11 11 0 0 1 0 15', mute: 'M4 11v6h4l6 5V6l-6 5zM18 11l6 6M24 11l-6 6', pause: 'M9 5v18M19 5v18', next: 'M6 5l12 9-12 9zM22 5v18', prev: 'M22 5L10 14l12 9zM6 5v18',
  fan: 'M14 12a2 2 0 1 0 0 4a2 2 0 1 0 0-4M13 12C8 5 17 1 16 8c0 2-1 3-2 4M16 15c9 1 7 10 1 5c-1-1-2-2-2-4M12 15c-3 8-11 3-5-1c2-1 3-1 5 0', blinds: 'M4 4h20M6 4v17M22 4v17M6 9h16M6 13h16M6 17h16M6 21h16', vacuum: 'M14 4a10 10 0 1 0 0 20a10 10 0 1 0 0-20M14 11a3 3 0 1 0 0 6a3 3 0 1 0 0-6', gauge: 'M4 20a10.500 10.500 0 1 1 20 0M14 18l5-7', bell: 'M7 19V12a7 7 0 0 1 14 0v7l2 2H5zM12 24h4',
  plus: 'M14 5v18M5 14h18', minus: 'M5 14h18', bulb: 'M10.500 20h7M11.500 24h5M14 4a7.500 7.500 0 0 0-4 13.800V20h8v-2.200A7.500 7.500 0 0 0 14 4z', lock: 'M6 13h16v11H6zM9 13V9a5 5 0 0 1 10 0v4', unlock: 'M6 13h16v11H6zM9 13V9a5 5 0 0 1 9.600-2', garage: 'M4 24V11l10-6 10 6v13M8 24V14h12v10M8 17.500h12M8 21h12', video: 'M3 8h15v12H3zM18 13l7-4v10l-7-4', left: 'M17 5l-9 9 9 9', right: 'M11 5l9 9-9 9', play: 'M8 4l15 10L8 24z', full: 'M4 10V4h6M18 4h6v6M24 18v6h-6M10 24H4v-6', x: 'M6 6l16 16M22 6L6 22',
  moon: 'M23 17A10 10 0 1 1 12 4a8 8 0 0 0 11 13z', sun: 'M14 9a5 5 0 1 0 0 10a5 5 0 1 0 0-10M14 2v2M14 24v2M2 14h2M24 14h2M5.500 5.500l1.500 1.500M21 21l1.500 1.500M22.500 5.500L21 7M7 21l-1.500 1.500', check: 'M5 14.500l6 6L23 7',
};
export function icon(name, size = 30, width = 2.2) {
  const s = svg('svg', { viewBox: '0 0 28 28', width: size, height: size, fill: 'none', stroke: 'currentColor', 'stroke-width': width, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' });
  s.append(svg('path', { d: PATHS[name] }));
  return s;
}
function svg(tag, attrs) {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}
export const SKY = { clear: 'Clear', partly: 'Partly cloudy', cloudy: 'Cloudy', fog: 'Fog', rain: 'Rain', snow: 'Snow', storm: 'Thunderstorm' };
export function sky(w, size = 52) {
  const s = svg('svg', { viewBox: '0 0 68 64', width: size, height: Math.round(size * 0.94), role: 'img', 'aria-label': SKY[w.kind], class: 'sky' });
  const sun = (cx, cy, r) => (w.day === false ? svg('path', { d: `M${cx + r} ${cy + r * 0.3}A${r} ${r} 0 1 1 ${cx - r * 0.2} ${cy - r}a${r * 0.8} ${r * 0.8} 0 0 0 ${r * 1.2} ${r * 1.3}z`, fill: '#C9BFE6' }) : svg('circle', { cx, cy, r, fill: '#F2B632' }));
  const cloud = (y = 0) => svg('path', { d: `M20 ${50 + y}a12 12 0 0 1 1-24 17 17 0 0 1 32-2 13 13 0 0 1 1 26z`, class: 'cloud' });
  const drops = (d, c, w2 = 4) => svg('path', { d, stroke: c, 'stroke-width': w2, 'stroke-linecap': 'round', fill: 'none' });
  if (w.kind === 'clear') s.append(sun(34, 32, 22));
  else if (w.kind === 'partly') s.append(sun(25, 21, 15), cloud(4));
  else if (w.kind === 'cloudy') s.append(cloud(2));
  else if (w.kind === 'fog') s.append(cloud(-8), drops('M14 52h40M22 60h24', 'var(--cloud)'));
  else if (w.kind === 'rain') s.append(cloud(-8), drops('M24 50l-3 9M37 50l-3 9M50 50l-3 9', '#4E9BE0'));
  else if (w.kind === 'snow') s.append(cloud(-8), drops('M22 52v.1M36 52v.1M50 52v.1M29 60v.1M43 60v.1', '#7DB6EA', 6));
  else s.append(cloud(-8), drops('M37 46l-7 8h8l-6 8', '#F2B632'));
  return s;
}

// --- server
export class ApiError extends Error { constructor(m, status) { super(m); this.status = status; } }
export async function api(path, body) {
  let r;
  const stop = new AbortController(), t = setTimeout(() => stop.abort(), body ? 45000 : 15000);
  try {
    r = await fetch('/api/' + path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: stop.signal } : { signal: stop.signal });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new ApiError(data.error || 'That did not work. Try again.', r.status);
    return data;
  } catch (e) {
    throw e instanceof ApiError ? e : new ApiError('The frame could not be reached. Try again.', 0);
  } finally { clearTimeout(t); }
}

// --- time. "Now" and "today" follow the household time zone from the settings, not this device.
let offset = 0, zone, twelve = true, fmt;
export function setClock(s) {
  offset = s.now - Date.now(); twelve = s.clock === 12;
  if (zone !== s.tz) { zone = s.tz; fmt = new Intl.DateTimeFormat('en-US', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }); }
}
export const nowMs = () => Date.now() + offset;
export function now() {
  const p = Object.fromEntries(fmt.formatToParts(nowMs()).map((x) => [x.type, x.value]));
  return { date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}`, mins: +p.hour * 60 + +p.minute };
}
export const plus = (iso, n) => { const d = new Date(iso + 'T00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
export const weekday = (iso) => new Date(iso + 'T00:00Z').getUTCDay();
export const say = (iso, o) => new Date(iso + 'T00:00Z').toLocaleDateString('en-US', { timeZone: 'UTC', ...o });
export const longDay = (iso) => say(iso, { weekday: 'long', month: 'long', day: 'numeric' });
export const shortDay = (iso, today) => (iso === today ? 'Today' : say(iso, { weekday: 'short' }) + ' ' + +iso.slice(8));
export const toMins = (t) => +t.slice(0, 2) * 60 + +t.slice(3);
export const fromMins = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
export function clock(t, small) { // '13:30' -> '1:30 pm'; on the hour -> '1 pm'
  const [H, M] = [+t.slice(0, 2), t.slice(3)];
  if (!twelve) return [t.replace(/^0(?=\d)/, small ? '0' : ''), ''];
  return [((H + 11) % 12) + 1 + ':' + M, H < 12 ? 'am' : 'pm'];
}
export const when = (t) => { const [a, b] = clock(t); return b ? `${a.replace(':00', '')} ${b}` : a; };
export const evTime = (e) => (e.from ? when(e.from) : e.until ? 'until ' + when(e.until) : '');
export const isBar = (e) => e.all_day || (!e.from && !e.until);
export function ago(ts) {
  const m = Math.max(0, Math.round((nowMs() / 1000 - ts) / 60));
  return m < 1 ? 'Just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} hr ago` : `${Math.round(m / 1440)} days ago`;
}
export const lengthText = (m) => (m < 60 ? `${m} min` : m % 60 ? `${Math.floor(m / 60)} hr ${m % 60} min` : m === 60 ? '1 hour' : `${m / 60} hours`);

// --- data: one small check every few seconds, then only what changed is fetched again
export class Data {
  constructor(onchange) { this.onchange = onchange; this.live = {}; this.s = null; this.ok = 0; }
  want(name, path, rev) { // keep this up to date from now on
    const old = this.live[name];
    if (old && old.path === path) return old.value;
    this.live[name] = { path, rev, value: old && name !== 'events' ? old.value : undefined };
    this.load(name);
    return this.live[name].value;
  }
  async load(name) {
    const slot = this.live[name];
    try {
      const value = await api(slot.path);
      if (this.live[name] === slot) { slot.value = value; slot.stale = false; this.onchange(name); }
    } catch { slot.stale = true; }
  }
  async check() {
    let s;
    try { s = await api('state'); } catch { this.onchange('offline'); return; }
    const old = this.s;
    if (old && old.version !== s.version) { location.reload(); return; }
    setClock(s); this.s = s; this.ok = Date.now();
    const same = (k) => old && old.boot === s.boot && old.today === s.today && old.revs[k] === s.revs[k];
    for (const [name, slot] of Object.entries(this.live)) if (slot.stale || !same(slot.rev)) this.load(name);
    this.onchange('state', old);
  }
  start() { const loop = async () => { await this.check(); setTimeout(loop, 8000); }; return loop(); }
}
