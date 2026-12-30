// A board for fingers. The rules and the computer player are GarboChess (chess/garbochess.js).
{
self.onmessage = null; // the engine listens here when it runs as a worker; it does not here
const $ = (i) => document.getElementById(i);
const BASE = '<path d="M20 92h60v-9H20z"/>';
const SHAPE = {
  1: '<path d="M30 83h40c-2-14-11-20-12-30h6v-7h-6a15 15 0 1 0-16 0h-6v7h6c-1 10-10 16-12 30z"/>' + BASE,
  2: '<path d="M28 83h46c4-34-4-58-30-66l-3-9-7 11c-8 8-14 18-18 29l8 9 12-6c4 0 8-2 10-5 1 14-18 20-18 37z"/><circle cx="38" cy="32" r="3" fill="currentColor"/>' + BASE,
  3: '<path d="M30 83h40l-9-22c12-14 6-30-11-43-17 13-23 29-11 43z"/><circle cx="50" cy="13" r="6"/><path d="M50 32v18M42 41h16" fill="none"/>' + BASE,
  4: '<path d="M29 83h42l-5-42h8V14H63v9h-8v-9H45v9h-8v-9H26v27h8z"/>' + BASE,
  5: '<path d="M27 83h46l9-52-16 22-4-34-12 30-12-30-4 34-16-22z"/><circle cx="18" cy="27" r="5"/><circle cx="38" cy="15" r="5"/><circle cx="62" cy="15" r="5"/><circle cx="82" cy="27" r="5"/>' + BASE,
  6: '<path d="M28 83h44c18-22 10-42-8-40-7 1-11 5-14 11-3-6-7-10-14-11-18-2-26 18-8 40z"/><path d="M50 42V8M40 18h20" fill="none" stroke-width="7"/>' + BASE,
};
const NAME = ['', 'pawn', 'knight', 'bishop', 'rook', 'queen', 'king'];
const sq = (i) => MakeSquare(i >> 3, i & 7), pos = (s) => ((s >> 4) - 2) * 8 + (s & 15) - 4;
const from = (m) => pos(m & 255), to = (m) => pos((m >> 8) & 255);
let level = 0, over = true, busy = false, pick = -1, moves = [], done = [], game = 0;
$('board').innerHTML = Array.from({ length: 64 }, (_, i) => `<button data-i="${i}" class="${((i >> 3) + i) & 1 ? 'd' : ''}"></button>`).join('');
const cells = [...$('board').children];

function draw() {
  const last = done[done.length - 1], can = pick < 0 ? [] : moves.filter((m) => from(m) === pick).map(to);
  cells.forEach((b, i) => {
    const p = g_board[sq(i)], k = p & 7, white = !!(p & 8), key = k ? `${k}${white}` : '';
    if (b.dataset.p !== key) {
      b.dataset.p = key;
      b.innerHTML = k ? `<svg viewBox="0 0 100 100" fill="${white ? '#fff' : '#2b2f36'}" stroke="${white ? '#2b2f36' : '#dfe5ea'}" color="${white ? '#2b2f36' : '#dfe5ea'}" stroke-width="3.5" stroke-linejoin="round" stroke-linecap="round">${SHAPE[k]}</svg>` : '';
    }
    b.setAttribute('aria-label', 'abcdefgh'[i & 7] + (8 - (i >> 3)) + (k ? ` ${white ? 'white' : 'black'} ${NAME[k]}` : ''));
    b.classList.toggle('on', i === pick);
    b.classList.toggle('can', can.includes(i));
    b.classList.toggle('has', !!k);
    b.classList.toggle('last', !!last && (from(last) === i || to(last) === i));
    b.classList.toggle('check', !over && g_inCheck && k === 6 && white === !!g_toMove);
  });
  $('undo').hidden = over || busy || !done.length;
  $('top').textContent = over ? '' : (busy ? 'The wall is thinking' : level ? 'Your turn' : g_toMove ? 'White’s turn' : 'Black’s turn') + (g_inCheck ? ', check!' : '');
}
function end(title) {
  over = true;
  const id = game;
  setTimeout(() => { if (id !== game) return; $('title').textContent = title; $('msg').textContent = 'Play again?'; $('menu').hidden = false; }, 1500);
}
function play(m) {
  if (!MakeMove(m)) return;
  done.push(m); pick = -1; moves = GenerateValidMoves(); busy = false;
  const left = g_board.reduce((n, p, i) => n + (p !== 128 && p & 7 ? 1 : 0), 0);
  if (!moves.length) end(!g_inCheck ? 'A draw!' : level ? (g_toMove ? 'The wall wins!' : 'You win!') : `${g_toMove ? 'Black' : 'White'} wins!`);
  else if (g_move50 >= 100 || left <= 2) end('A draw!');
  else if (level && !g_toMove) { busy = true; const id = game; draw(); setTimeout(() => id === game && think(), 350); return; }
  draw();
}
function think() {
  if (level === 1 && Math.random() < 0.4) return play(moves[Math.floor(Math.random() * moves.length)]);
  g_timeout = level === 3 ? 900 : 400;
  let best = 0;
  Search((m) => { best = m; }, level === 1 ? 1 : level === 2 ? 3 : 99, null);
  play(moves.includes(best) ? best : moves[0]);
}
$('board').addEventListener('click', (e) => {
  const b = e.target.closest('button'); if (!b || over || busy) return;
  const i = +b.dataset.i, go = moves.filter((m) => from(m) === pick && to(m) === i);
  if (go.length) return play(go.find((m) => m & moveflagPromoteQueen) ?? go[0]); // a pawn at the far end becomes a queen
  pick = i !== pick && moves.some((m) => from(m) === i) ? i : -1;
  draw();
});
$('undo').addEventListener('click', () => {
  if (busy || over) return;
  for (let n = level ? 2 : 1; n && done.length; n--) UnmakeMove(done.pop());
  pick = -1; moves = GenerateValidMoves(); draw();
});
document.querySelector('nav').addEventListener('click', (e) => {
  if (!e.target.dataset.m) return;
  level = +e.target.dataset.m; game++; ResetGame(); done = []; pick = -1; busy = false; over = false; moves = GenerateValidMoves(); $('menu').hidden = true; draw();
});
ResetGame(); draw();
window.game = { get over() { return over; }, get busy() { return busy; }, get moves() { return moves.map((m) => [from(m), to(m)]); }, get count() { return done.length; } };
}
