// Pool for fingers: pull back like a slingshot, let go to shoot. The table is 200 by 100.
{
const $ = (i) => document.getElementById(i), c = $('c'), x = c.getContext('2d'), TAU = Math.PI * 2, R = 2.9, HOLE = 5.4, MAX = 270;
const HOLES = [[0, 0], [100, -1.6], [200, 0], [0, 100], [100, 101.6], [200, 100]], COL = { red: '#e5262f', yellow: '#ffcf3a', black: '#17191c', cue: '#fff' };
let W, H, D, k, ox, oy, balls = [], turn = 0, own = [null, null], solo = false, on = false, moving = false, pull = null, shot = null, was = 0, wait = 0, game = 0, hint = '';
function size() { D = Math.min(devicePixelRatio || 1, 2); W = innerWidth; H = innerHeight; c.width = W * D; c.height = H * D; k = Math.min(W / 220, (H - 150) / 118); ox = (W - 200 * k) / 2; oy = 68 + (H - 150 - 100 * k) / 2; }
addEventListener('resize', size); size();
const cue = () => balls.find((b) => b.kind === 'cue'), name = (p) => (solo ? (p ? 'The wall' : 'You') : `Player ${p + 1}`), other = (q) => (q === 'red' ? 'yellow' : 'red');
const goal = (p) => (own[p] ? (balls.some((b) => b.kind === own[p]) ? own[p] : 'black') : null);
function say() {
  const g = goal(turn), who = solo && !turn ? 'Your turn' : `${name(turn)}${solo ? ' is up' : '’s turn'}`;
  $('top').textContent = on ? `${hint ? hint + ' ' : ''}${who}${g ? `, ${g}` : ''}` : '';
}
function rack() {
  const kinds = ['red', 'yellow', 'red', 'yellow', 'black', 'red', 'yellow', 'red', 'yellow', 'yellow', 'red', 'yellow', 'red', 'red', 'yellow'];
  balls = [{ kind: 'cue', x: 50, y: 50, vx: 0, vy: 0 }];
  let n = 0;
  for (let r = 0; r < 5; r++) for (let i = 0; i <= r; i++) balls.push({ kind: kinds[n++], x: 145 + r * R * 1.76, y: 50 + (i - r / 2) * R * 2.04 + (Math.random() - 0.5) * 0.05, vx: 0, vy: 0 });
}
function shoot(a, power) { const b = cue(); b.vx = Math.cos(a) * power * MAX; b.vy = Math.sin(a) * power * MAX; moving = true; hint = ''; shot = { first: null, in: [] }; $('top').textContent = ''; }
function step(dt) {
  for (const b of balls) {
    b.x += b.vx * dt; b.y += b.vy * dt;
    const v = Math.hypot(b.vx, b.vy), n = Math.max(0, v - (22 + v * 0.35) * dt); if (v) { b.vx *= n / v; b.vy *= n / v; }
    const near = HOLES.some(([X, Y]) => Math.hypot(b.x - X, b.y - Y) < HOLE + 1.2);
    if (HOLES.some(([X, Y]) => Math.hypot(b.x - X, b.y - Y) < HOLE)) { b.gone = true; shot.in.push(b.kind); continue; }
    if (near) continue;
    if (b.x < R) { b.x = R; b.vx = Math.abs(b.vx) * 0.82; } if (b.x > 200 - R) { b.x = 200 - R; b.vx = -Math.abs(b.vx) * 0.82; }
    if (b.y < R) { b.y = R; b.vy = Math.abs(b.vy) * 0.82; } if (b.y > 100 - R) { b.y = 100 - R; b.vy = -Math.abs(b.vy) * 0.82; }
  }
  balls = balls.filter((b) => !b.gone);
  for (let i = 0; i < balls.length; i++) for (let j = i + 1; j < balls.length; j++) {
    const a = balls[i], b = balls[j], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy); if (d >= R * 2 || !d) continue;
    const nx = dx / d, ny = dy / d, over = (R * 2 - d) / 2, v = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny;
    a.x -= nx * over; a.y -= ny * over; b.x += nx * over; b.y += ny * over;
    if (v > 0) { const p = v * 0.97; a.vx -= p * nx; a.vy -= p * ny; b.vx += p * nx; b.vy += p * ny; }
    if (a.kind === 'cue' && !shot.first) shot.first = b.kind;
  }
}
function settle() {
  moving = false;
  const mine = own[turn], pots = shot.in, scratch = pots.includes('cue'), aim = shot.goal;
  if (pots.includes('black')) return end(aim === 'black' && !scratch ? turn : 1 - turn);
  const first = pots.find((p) => p === 'red' || p === 'yellow');
  if (!mine && first && !scratch) { own[turn] = first; own[1 - turn] = other(first); }
  const foul = scratch || !shot.first || (aim ? shot.first !== aim : shot.first === 'black');
  if (scratch) { let X = 50; while (balls.some((b) => Math.hypot(b.x - X, b.y - 50) < R * 2.1)) X -= R; balls.unshift({ kind: 'cue', x: X, y: 50, vx: 0, vy: 0 }); }
  const again = !foul && (own[turn] ? pots.includes(own[turn]) : false);
  hint = scratch ? 'White ball in.' : foul ? 'Foul.' : again ? 'Nice!' : '';
  if (!again) turn = 1 - turn;
  say(); wait = 0.9;
}
function end(p) { on = false; say(); $('title').textContent = solo && !p ? 'You win!' : `${name(p)} wins!`; $('msg').textContent = 'Play again?'; $('menu').hidden = false; }
const clear = (ax, ay, bx, by, skip) => { const L = Math.hypot(bx - ax, by - ay) || 1; return balls.every((b) => { if (skip.includes(b)) return true; const t = Math.max(0, Math.min(1, ((b.x - ax) * (bx - ax) + (b.y - ay) * (by - ay)) / (L * L))); return Math.hypot(ax + (bx - ax) * t - b.x, ay + (by - ay) * t - b.y) > R * 2; }); };
function think() {
  const q = cue(), g = goal(1), t = balls.filter((b) => (g ? b.kind === g : b.kind === 'red' || b.kind === 'yellow')); let best = null;
  for (const b of t) for (const [X, Y] of HOLES) {
    const d = Math.hypot(X - b.x, Y - b.y), gx = b.x - (X - b.x) / d * R * 2, gy = b.y - (Y - b.y) / d * R * 2, l = Math.hypot(gx - q.x, gy - q.y), cut = ((gx - q.x) * (X - b.x) + (gy - q.y) * (Y - b.y)) / (l * d);
    if (cut < 0.3 || !clear(q.x, q.y, gx, gy, [q, b]) || !clear(b.x, b.y, X, Y, [q, b])) continue;
    const s = cut * 120 - d - l * 0.5; if (!best || s > best.s) best = { s, a: Math.atan2(gy - q.y, gx - q.x), p: Math.min(0.85, 0.3 + (l + d / cut) / 330) };
  }
  if (!best) { const b = t.find((o) => clear(q.x, q.y, o.x, o.y, [q, o])) || t[0]; best = { a: Math.atan2(b.y - q.y, b.x - q.x), p: 0.5 }; }
  fire(best.a + (Math.random() - 0.5) * 0.035, best.p); // a little unsteady, so it can be beaten
}
function fire(a, p) { const g = goal(turn); shoot(a, p); shot.goal = g; }
const free = () => on && !moving && wait <= 0 && !(solo && turn);
c.addEventListener('pointerdown', (e) => { if (free() && !pull) pull = { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, dy: 0 }; });
c.addEventListener('pointermove', (e) => { if (pull?.id === e.pointerId) { pull.dx = pull.x - e.clientX; pull.dy = pull.y - e.clientY; } });
c.addEventListener('pointerup', (e) => { if (pull?.id !== e.pointerId) return; const p = power(); if (p > 0.04 && free()) fire(Math.atan2(pull.dy, pull.dx), p); pull = null; });
c.addEventListener('pointercancel', () => { pull = null; });
const power = () => Math.min(1, Math.hypot(pull.dx, pull.dy) / (Math.min(W, H) * 0.38));
function dot(X, Y, r, col) { x.fillStyle = col; x.beginPath(); x.arc(X, Y, r, 0, TAU); x.fill(); }
function frame(t) {
  const dt = Math.min(0.034, (t - was) / 1000 || 0); was = t;
  if (on && moving) { for (let i = 0; i < 12; i++) step(dt / 12); if (balls.every((b) => !b.vx && !b.vy)) settle(); } else if (on && wait > 0) { wait -= dt; if (wait <= 0) { hint = ''; say(); if (solo && turn) think(); } }
  x.setTransform(D, 0, 0, D, 0, 0); x.fillStyle = '#1d2f3a'; x.fillRect(0, 0, W, H);
  x.setTransform(D * k, 0, 0, D * k, D * ox, D * oy);
  x.fillStyle = '#6b3f1f'; x.beginPath(); x.roundRect(-9, -9, 218, 118, 6); x.fill(); x.fillStyle = '#8a5429'; x.beginPath(); x.roundRect(-7.5, -7.5, 215, 115, 5); x.fill();
  x.fillStyle = '#12805c'; x.fillRect(-2.5, -2.5, 205, 105); x.fillStyle = '#17966c'; x.fillRect(0, 0, 200, 100);
  x.strokeStyle = 'rgba(255,255,255,.25)'; x.lineWidth = 0.4; x.beginPath(); x.moveTo(50, 0); x.lineTo(50, 100); x.stroke();
  for (const [X, Y] of HOLES) dot(X, Y, HOLE, '#0b0f12');
  const q = cue();
  if (pull && q && power() > 0.02) {
    const a = Math.atan2(pull.dy, pull.dx), ux = Math.cos(a), uy = Math.sin(a), p = power(); let L = 300, hit = null;
    for (const b of balls) { if (b === q) continue; const dx = b.x - q.x, dy = b.y - q.y, al = dx * ux + dy * uy, h2 = dx * dx + dy * dy - al * al; if (al > 0 && h2 < 4 * R * R) { const l = al - Math.sqrt(4 * R * R - h2); if (l < L) { L = l; hit = b; } } }
    for (const [v, o, m] of [[ux, q.x, 200], [uy, q.y, 100]]) if (v) { const l = ((v > 0 ? m - R : R) - o) / v; if (l < L) { L = l; hit = null; } }
    const gx = q.x + ux * L, gy = q.y + uy * L;
    x.strokeStyle = '#fff'; x.lineWidth = 0.5; x.setLineDash([2, 1.6]); x.beginPath(); x.moveTo(q.x, q.y); x.lineTo(gx, gy); x.stroke();
    if (hit) { const d = Math.hypot(hit.x - gx, hit.y - gy); x.beginPath(); x.moveTo(hit.x, hit.y); x.lineTo(hit.x + (hit.x - gx) / d * 16, hit.y + (hit.y - gy) / d * 16); x.stroke(); }
    x.setLineDash([]); x.beginPath(); x.arc(gx, gy, R, 0, TAU); x.stroke();
    x.lineCap = 'round'; const s = R + 2 + p * 22; for (const [w, col] of [[2, '#5a3318'], [1.4, '#e8c07a']]) { x.strokeStyle = col; x.lineWidth = w; x.beginPath(); x.moveTo(q.x - ux * s, q.y - uy * s); x.lineTo(q.x - ux * (s + 70), q.y - uy * (s + 70)); x.stroke(); }
    x.fillStyle = 'rgba(0,0,0,.4)'; x.fillRect(60, 103.4, 80, 3); x.fillStyle = p > 0.75 ? '#ff5a4d' : '#ffd447'; x.fillRect(60, 103.4, 80 * p, 3);
  }
  for (const b of balls) { dot(b.x + 0.6, b.y + 0.8, R, 'rgba(0,0,0,.3)'); dot(b.x, b.y, R, COL[b.kind]); if (b.kind === 'black') { dot(b.x, b.y, R * 0.5, '#fff'); x.fillStyle = '#17191c'; x.font = '700 2.4px sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText('8', b.x, b.y + 0.1); } else dot(b.x - R * 0.35, b.y - R * 0.38, R * 0.24, b.kind === 'cue' ? '#dfe5ea' : 'rgba(255,255,255,.65)'); }
  requestAnimationFrame(frame);
}
document.querySelector('nav').addEventListener('click', (e) => { const m = e.target.dataset.m; if (!m) return; solo = m === '1'; turn = 0; own = [null, null]; hint = ''; pull = null; moving = false; wait = 0; rack(); on = true; $('menu').hidden = true; say(); });
rack();
window.game = { get balls() { return balls; }, get moving() { return moving; }, get on() { return on; }, get turn() { return turn; }, get own() { return own; }, get top() { return $('top').textContent; }, get wait() { return wait; }, set(b) { balls = b; }, own2(o) { own = o; } };
requestAnimationFrame(frame);
}
