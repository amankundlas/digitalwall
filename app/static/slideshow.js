// Two layers: the photo you see and the next one. Nothing else is held in memory.
import { h } from './common.js';

export class Slideshow {
  constructor(box) { this.box = box; this.slides = []; this.at = -1; this.on = false; this.seconds = 30; this.fade = true; this.turn = 0; }
  set(slides) {
    const key = JSON.stringify(slides);
    if (key === this.key) return;
    const seen = this.fresh ? null : this.slides[this.at]?.photos[0]; // a new order starts from its first photo
    this.fresh = false;
    this.key = key; this.slides = slides; this.ready = null;
    this.at = slides.findIndex((s) => s.photos[0] === seen);
    if (this.at < 0) this.step(1); else this.plan();
  }
  run(on) { if (on !== this.on || this.seconds !== this.was) { this.on = on; this.was = this.seconds; this.plan(); } }
  plan() { clearTimeout(this.timer); if (this.on && this.slides.length > 1) this.timer = setTimeout(() => this.step(1), this.seconds * 1000); }
  async build(i) {
    const s = this.slides[i], img = (k, cls) => h('img', { src: `/photo/${k}.jpg`, alt: cls === 'back' ? '' : 'Family photo', class: cls });
    const el = h('div', { class: 'slide' + (s.blur ? ' blur' : s.photos.length > 1 ? ' twin' : '') }, s.blur && img(s.photos[0] + '-blur', 'back'), s.photos.map((k) => img(k, '')));
    await Promise.all([...el.querySelectorAll('img')].map((x) => x.decode())); // ready before it fades in
    return el;
  }
  async step(n, tries = 0) {
    if (!this.slides.length) { this.box.replaceChildren(); return; }
    clearTimeout(this.timer);
    const turn = ++this.turn, i = (Math.max(this.at, n > 0 ? -1 : 0) + n + this.slides.length) % this.slides.length;
    let el;
    try { el = this.ready?.i === i ? await this.ready.el : await this.build(i); } catch { el = null; }
    if (turn !== this.turn) return;
    this.at = i; this.ready = null;
    if (!el) { // a missing file: move on, but slowly if everything is missing
      this.timer = setTimeout(() => this.step(n, tries + 1), tries < this.slides.length ? 300 : 15000);
      return;
    }
    const old = [...this.box.children];
    this.box.append(el);
    if (this.fade && old.length) { el.getBoundingClientRect(); el.classList.add('in'); setTimeout(() => old.forEach((o) => o.remove()), 1500); } else { el.classList.add('in', 'instant'); old.forEach((o) => o.remove()); }
    this.plan();
    if (this.slides.length > 1) setTimeout(() => { if (turn === this.turn) { const j = (i + 1) % this.slides.length, p = this.build(j); p.catch(() => {}); this.ready = { i: j, el: p }; } }, 3000);
  }
}
