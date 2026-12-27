// Thermostats, cameras, lights and locks. Used by the wall screen and the phone page.
import { h, icon, api } from './common.js';

const DOES = { heating: 'Heating', cooling: 'Cooling', idle: 'Idle', fan: 'Fan on', drying: 'Drying', off: 'Off', preheating: 'Warming up', defrosting: 'Defrosting' };
const MODES = { off: 'Off', heat: 'Heat', cool: 'Cool', heat_cool: 'Heat and cool', auto: 'Auto' };
const deg = (n) => (n === null || n === undefined ? '–' : `${Math.round(n * 10) / 10}°`);

export class Devices {
  // ui: draw(), note(text), ask(title, text, ok, then), unlock(then), live(element, stop)
  constructor(data, ui) { this.data = data; this.ui = ui; this.waiting = {}; this.busy = new Set(); this.pictures = {}; }
  get value() { return this.data.live.home?.value; }
  show() { this.data.want('home', 'home', 'home'); clearInterval(this.timer); this.data.load('home'); this.timer = setInterval(() => this.data.load('home'), 5000); }
  hide() { clearInterval(this.timer); this.timer = null; }
  get showing() { return !!this.timer; }

  async act(d, action, value, tried) {
    this.busy.add(d.id); this.ui.draw();
    try {
      const got = await api('home/act', { id: d.id, action, value });
      if (this.data.live.home) this.data.live.home.value = got;
      setTimeout(() => this.showing && this.data.load('home'), 1500); // some devices take a moment to report back
    } catch (e) {
      if (e.status === 401 && !tried) this.ui.unlock(() => this.act(d, action, value, true)); else this.ui.note(e.message);
    }
    this.busy.delete(d.id); this.ui.draw();
  }

  view() {
    const v = this.value;
    if (!v) return [h('p', { class: 'empty' }, 'Looking for your devices…')];
    const of = (...k) => v.devices.filter((d) => k.includes(d.kind)), big = [...of('climate').map((d) => this.thermostat(d)), ...of('camera').map((d) => this.camera(d))], small = of('switch', 'lock', 'cover', 'scene');
    return [v.error && h('p', { class: 'err' }, `Not up to date: ${v.error}.`), big.length > 0 && h('div', { class: 'bigs' }, big), small.length > 0 && h('div', { class: 'smalls' }, small.map((d) => this.toggle(d)))];
  }

  thermostat(d) {
    const w = this.waiting[d.id], range = d.set === null && d.low !== null && d.high !== null, step = (part, n) => () => {
      const now = this.waiting[d.id] || { set: d.set, low: d.low, high: d.high }, next = { ...now, [part]: Math.min(d.max ?? 99, Math.max(d.min ?? 0, now[part] + n * d.step)) };
      if (range && next.low >= next.high) return;
      clearTimeout(now.timer);
      next.timer = setTimeout(async () => { await this.act(d, 'set', range ? [next.low, next.high] : next.set); delete this.waiting[d.id]; this.ui.draw(); }, 1200); // several taps become one change
      this.waiting[d.id] = next; this.ui.draw();
    };
    const val = w || d, row = (part, label) => h('div', { class: 'setrow' }, h('button', { class: 'round', 'aria-label': `${label} down`, onclick: step(part, -1) }, icon('minus', 28, 3)), h('div', null, h('b', null, deg(val[part])), h('span', null, label)), h('button', { class: 'round', 'aria-label': `${label} up`, onclick: step(part, 1) }, icon('plus', 28, 3)));
    const chip = (label, on, act) => h('button', { class: 'chip', 'aria-pressed': String(on), onclick: act }, label);
    return h('section', { class: 'card climate' + (d.action === 'heating' ? ' hot' : d.action === 'cooling' ? ' cold' : '') }, h('div', { class: 'cardtop' }, h('h2', null, d.name), h('span', null, d.ok ? (d.eco ? 'Eco' : DOES[d.action] || MODES[d.state] || '') : 'Offline')),
      h('div', { class: 'inside' }, h('b', null, deg(d.now)), h('span', null, 'Inside', d.humidity ? h('br') : '', d.humidity ? `${Math.round(d.humidity)}% humidity` : '')),
      d.ok && (d.eco ? h('p', { class: 'soft' }, 'Eco sets the temperature by itself.') : range ? [row('low', 'Heat to'), row('high', 'Cool to')] : d.set !== null ? row('set', 'Set to') : h('p', { class: 'soft' }, 'Choose a mode to set a temperature.')),
      d.ok && h('div', { class: 'modes' }, d.modes.map((m) => chip(MODES[m], !d.eco && d.state === m, () => this.act(d, 'mode', m))), d.has_eco && chip('Eco', d.eco, () => this.act(d, 'preset', d.eco ? 'none' : 'eco'))));
  }

  picture(d) { // kept between redraws, and asked for again once a minute
    const p = this.pictures[d.id] ||= { img: h('img', { alt: '', onerror: (e) => { e.target.hidden = true; }, onload: (e) => { e.target.hidden = false; } }), at: 0 };
    if (Date.now() - p.at > 60000) { p.at = Date.now(); p.img.src = `/api/home/picture/${d.id}?t=${p.at}`; }
    return p.img;
  }
  camera(d) {
    return h('button', { class: 'card camera', 'aria-label': `Live view, ${d.name}`, disabled: !d.ok, onclick: () => this.watch(d) }, icon('video', 64, 1.8), d.ok && this.picture(d), h('span', { class: 'camname' }, d.name, h('small', null, d.ok ? 'Tap for live view' : 'Offline')));
  }

  toggle(d) {
    const on = { lock: ['unlocked', 'open', 'opening', 'unlocking'], cover: ['open', 'opening'] }[d.kind]?.includes(d.state) ?? d.state === 'on', moving = this.busy.has(d.id) || /ing$/.test(d.state);
    const words = { switch: on ? 'On' : 'Off', lock: { locked: 'Locked', unlocked: 'Unlocked', jammed: 'Jammed' }[d.state] || 'Moving', cover: { open: 'Open', closed: 'Closed' }[d.state] || 'Moving', scene: 'Tap to start' }[d.kind];
    const pic = { switch: 'bulb', lock: on ? 'unlock' : 'lock', cover: 'garage', scene: 'play' }[d.kind];
    const go = () => {
      if (d.kind === 'scene') { this.act(d, 'on'); this.ui.note(`Started ${d.name}.`); return; }
      if (on) return this.act(d, 'off');
      if (d.kind === 'switch') return this.act(d, 'on');
      const does = d.kind === 'lock' ? 'Unlock' : 'Open'; // a stray touch should never open a door
      this.ui.ask(`${does} ${d.name}?`, d.pin ? 'This needs the PIN.' : '', does, () => (d.pin ? this.ui.unlock(() => this.act(d, 'on')) : this.act(d, 'on')));
    };
    return h('button', { class: 'toggle' + (on && d.ok ? (d.kind === 'switch' ? ' on' : ' warn') : ''), disabled: !d.ok || moving, 'aria-pressed': d.kind === 'switch' ? String(on) : null, onclick: go }, icon(pic, 34, 2), h('span', null, h('b', null, d.name), h('small', null, !d.ok ? 'Offline' : moving && d.kind !== 'scene' ? 'Working…' : words)));
  }

  // Live video goes straight from the camera to this screen; the frame only makes the introduction.
  watch(d) {
    const video = h('video', { autoplay: true, playsinline: true, muted: true }), say = h('p', { role: 'status' }, 'Starting the camera…'), sound = h('button', { class: 'quiet', hidden: true, onclick: () => { video.muted = !video.muted; sound.textContent = video.muted ? 'Sound on' : 'Sound off'; } }, 'Sound on'), again = h('button', { class: 'primary', hidden: true, onclick: () => start() }, 'Start again');
    video.muted = true;
    let pc = null, key = null, timer = null, stills = null, turn = 0;
    const stop = () => { turn++; clearTimeout(timer); clearInterval(stills); pc?.close(); pc = null; video.srcObject = null; if (key) api('home/live/stop', { live: key }).catch(() => {}); key = null; };
    const end = (text) => { stop(); say.textContent = text; say.hidden = false; again.hidden = false; sound.hidden = true; };
    const slides = (why) => { // cameras without live video still get a fresh picture every 2 seconds
      const img = h('img', { alt: d.name }), next = () => { const n = new Image(); n.onload = () => { img.src = n.src; if (!img.parentNode) { video.replaceWith(img); say.hidden = true; } }; n.onerror = () => { if (!img.parentNode) end(why); }; n.src = `/api/home/picture/${d.id}?t=${Date.now()}`; };
      next(); stills = setInterval(next, 2000);
    };
    const start = async () => {
      const mine = ++turn; again.hidden = true; say.hidden = false; say.textContent = 'Starting the camera…';
      try {
        const o = await api('home/live/' + d.id);
        if (mine !== turn) return;
        const conn = pc = new RTCPeerConnection(o.configuration), stream = new MediaStream();
        conn.addTransceiver('audio', { direction: 'recvonly' }); conn.addTransceiver('video', { direction: 'recvonly' });
        if (o.dataChannel) conn.createDataChannel(o.dataChannel);
        conn.ontrack = (e) => { stream.addTrack(e.track); if (!video.srcObject) video.srcObject = stream; };
        conn.onconnectionstatechange = () => { if (mine === turn && ['failed', 'disconnected'].includes(conn.connectionState)) end('The live view stopped.'); };
        video.onplaying = () => { say.hidden = true; sound.hidden = !stream.getAudioTracks().length; };
        await conn.setLocalDescription(await conn.createOffer());
        await new Promise((ok) => { if (conn.iceGatheringState === 'complete') return ok(); conn.onicegatheringstatechange = () => conn.iceGatheringState === 'complete' && ok(); setTimeout(ok, 2000); });
        const got = await api('home/live/' + d.id, { offer: conn.localDescription.sdp });
        if (mine !== turn) { api('home/live/stop', { live: got.live }).catch(() => {}); return; }
        key = got.live;
        await conn.setRemoteDescription({ type: 'answer', sdp: got.answer });
        for (const c of got.candidates) await conn.addIceCandidate(c).catch(() => {});
        timer = setTimeout(() => end('Live view stops after 5 minutes.'), 290000);
        setTimeout(() => { if (mine === turn && !say.hidden && !video.currentTime) end('No picture arrived from the camera.'); }, 20000);
      } catch (e) { if (mine === turn) { pc?.close(); slides(e.message || 'The camera did not start.'); } }
    };
    this.ui.live(d.name, h('div', { class: 'live' }, video, say, h('div', { class: 'livebtns' }, sound, again)), stop);
    start();
  }
}
