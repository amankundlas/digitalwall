{
const $=i=>document.getElementById(i);let g,turn,solo,over=true,lock=false;
$('board').innerHTML=Array.from({length:7},(_,c)=>`<button data-c="${c}" aria-label="Column ${c+1}">${'<i></i>'.repeat(6)}</button>`).join('');
const cell=(c,r)=>$('board').children[c].children[r],free=c=>{for(let r=5;r>=0;r--)if(!g[c][r])return r;return-1};
function line(c,r,p){for(const[dx,dy]of[[1,0],[0,1],[1,1],[1,-1]]){const o=[[c,r]];for(const s of[1,-1])for(let i=1;i<4&&g[c+dx*i*s]?.[r+dy*i*s]===p;i++)o.push([c+dx*i*s,r+dy*i*s]);if(o.length>3)return o}}
const say=()=>$('top').textContent=over?'':turn===1?(solo?'Your turn':'Red’s turn'):solo?'The wall is thinking':'Yellow’s turn';
function wins(c,p){const r=free(c);if(r<0)return false;g[c][r]=p;const w=!!line(c,r,p);g[c][r]=0;return w}
function pick(){const o=[3,2,4,1,5,0,6].filter(c=>free(c)>=0);for(const p of[2,1]){const w=o.find(c=>wins(c,p));if(w!==undefined)return w}
 const ok=o.filter(c=>{const r=free(c);g[c][r]=2;const bad=wins(c,1);g[c][r]=0;return!bad}),l=ok.length?ok:o;return l[Math.floor(Math.random()*Math.min(3,l.length))]}
function drop(c){const r=free(c);if(over||r<0)return;const p=turn;g[c][r]=p;const e=cell(c,r);e.className=(p===1?'a':'b')+' new';e.style.setProperty('--n',r);const w=line(c,r,p),full=g.every(q=>q[0]);
 if(w||full){over=true;w?.forEach(([a,b])=>cell(a,b).classList.add('win'));setTimeout(()=>{$('title').textContent=!w?'A draw!':solo?(p===1?'You win!':'The wall wins!'):(p===1?'Red':'Yellow')+' wins!';$('msg').textContent='Play again?';$('menu').hidden=false},1300);say();return}
 turn=3-p;say();if(solo&&turn===2){lock=true;setTimeout(()=>{lock=false;drop(pick())},650)}}
$('board').addEventListener('click',e=>{const b=e.target.closest('button');if(b&&!lock)drop(+b.dataset.c)});
document.querySelector('nav').addEventListener('click',e=>{const m=e.target.dataset.m;if(!m)return;solo=m==='1';g=Array.from({length:7},()=>Array(6).fill(0));turn=1;over=false;lock=false;document.querySelectorAll('#board i').forEach(i=>i.className='');$('menu').hidden=true;say()});window.game={get over(){return over},get g(){return g}};
}
