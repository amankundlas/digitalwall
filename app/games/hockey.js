{
const $=i=>document.getElementById(i),c=$('c'),x=c.getContext('2d'),T=Math.PI*2;let W,H,D,L,B,wide,on=false,solo=false,score=[0,0],puck,pad,hold=new Map(),was=0,wait=0,flash=0;
// The table is L long and B across; tall screens turn it on its end.
const toT=(X,Y)=>wide?[X,Y]:[H-Y,X],R=()=>B*.085,PR=()=>B*.052;
function size(){D=Math.min(devicePixelRatio||1,2);W=innerWidth;H=innerHeight;wide=W>=H;L=wide?W:H;B=wide?H:W;c.width=W*D;c.height=H*D;reset(0)}
function reset(to){puck={x:L/2+(to?to*L*.12:0),y:B/2,vx:0,vy:0};pad=[{x:L*.15,y:B/2,vx:0,vy:0},{x:L*.85,y:B/2,vx:0,vy:0}].map(p=>({...p,tx:p.x,ty:p.y}));wait=.6}
addEventListener('resize',size);size();
const aim=(p,X,Y)=>{const r=R(),o=pad[p];o.tx=Math.max(p?L/2+r:r,Math.min(p?L-r:L/2-r,X));o.ty=Math.max(r,Math.min(B-r,Y))};
c.addEventListener('pointerdown',e=>{const[X,Y]=toT(e.clientX,e.clientY),p=X<L/2?0:1;if(solo&&p)return;hold.set(e.pointerId,p);aim(p,X,Y)});
c.addEventListener('pointermove',e=>{const p=hold.get(e.pointerId);if(p!==undefined)aim(p,...toT(e.clientX,e.clientY))});for(const n of['pointerup','pointercancel'])c.addEventListener(n,e=>hold.delete(e.pointerId));
function goal(p){score[p]++;flash=.8;reset(p?-1:1);if(score[p]>=7){on=false;$('title').textContent=solo?(p?'The wall wins!':'You win!'):`${p?'Yellow':'Blue'} wins!`;$('msg').textContent=`${Math.max(...score)} to ${Math.min(...score)}. Rematch?`;$('menu').hidden=false}}
function step(dt){
 if(solo){const o=pad[1],q=puck,spd=B*.62*dt;let gx=L*.86,gy=B/2+(q.y-B/2)*.55;if(q.x>L*.52&&Math.hypot(q.vx,q.vy)<B*1.3){gx=q.x+R()*.4;gy=q.y}const d=Math.hypot(gx-o.tx,gy-o.ty)||1,k=Math.min(1,spd/d);aim(1,o.tx+(gx-o.tx)*k,o.ty+(gy-o.ty)*k)}
 for(const o of pad){const max=B*5*dt,dx=o.tx-o.x,dy=o.ty-o.y,d=Math.hypot(dx,dy),k=d>max?max/d:1;o.vx=dx*k/dt;o.vy=dy*k/dt;o.x+=dx*k;o.y+=dy*k}
 if(wait>0){wait-=dt;return}
 const q=puck,r=PR(),g=B*.19;q.x+=q.vx*dt;q.y+=q.vy*dt;const f=Math.pow(.72,dt);q.vx*=f;q.vy*=f;
 if(q.y<r){q.y=r;q.vy=Math.abs(q.vy)*.92}if(q.y>B-r){q.y=B-r;q.vy=-Math.abs(q.vy)*.92}
 const mouth=Math.abs(q.y-B/2)<g;if(q.x<r&&!mouth){q.x=r;q.vx=Math.abs(q.vx)*.92}if(q.x>L-r&&!mouth){q.x=L-r;q.vx=-Math.abs(q.vx)*.92}
 if(q.x<-r)return goal(1);if(q.x>L+r)return goal(0);
 for(const o of pad){const dx=q.x-o.x,dy=q.y-o.y,d=Math.hypot(dx,dy)||.01,m=r+R();if(d<m){const nx=dx/d,ny=dy/d;q.x=o.x+nx*m;q.y=o.y+ny*m;const v=(q.vx-o.vx)*nx+(q.vy-o.vy)*ny;if(v<0){q.vx-=1.8*v*nx;q.vy-=1.8*v*ny}q.y=Math.max(r,Math.min(B-r,q.y))}}
 const s=Math.hypot(q.vx,q.vy),cap=B*2.4;if(s>cap){q.vx*=cap/s;q.vy*=cap/s}
 if(q.x<L*.5+1&&q.x>L*.5-1&&s<2)q.vx=B*.05;
}
const disc=(X,Y,r,a,b)=>{x.fillStyle='rgba(0,0,0,.25)';x.beginPath();x.arc(X+r*.12,Y+r*.16,r,0,T);x.fill();x.fillStyle=a;x.beginPath();x.arc(X,Y,r,0,T);x.fill();x.fillStyle=b;x.beginPath();x.arc(X,Y,r*.45,0,T);x.fill()};
function frame(t){const dt=Math.min(.034,(t-was)/1000||.016);was=t;if(on)for(let i=0;i<3&&on;i++)step(dt/3);flash=Math.max(0,flash-dt);
 x.setTransform(D,0,0,D,0,0);if(!wide)x.transform(0,-1,1,0,0,H);x.fillStyle=flash>.6?'#ff6a5e':'#d9342b';x.fillRect(0,0,L,B);x.strokeStyle='rgba(255,255,255,.75)';x.lineWidth=B*.008;x.strokeRect(B*.012,B*.012,L-B*.024,B*.976);x.beginPath();x.moveTo(L/2,0);x.lineTo(L/2,B);x.stroke();x.beginPath();x.arc(L/2,B/2,B*.17,0,T);x.stroke();for(const X of[0,L]){x.beginPath();x.arc(X,B/2,B*.27,0,T);x.stroke();x.fillStyle='#4a0b07';x.fillRect(X?L-B*.022:0,B/2-B*.19,B*.022,B*.38)}
 x.fillStyle='rgba(255,255,255,.9)';x.font=`400 ${B*.13}px 'Lilita One',sans-serif`;x.textAlign='center';x.textBaseline='middle';for(const p of[0,1]){x.save();x.translate(L/2+(p?1:-1)*B*.27,B*.12);if(!wide)x.rotate(Math.PI/2);x.fillText(score[p],0,0);x.restore()}
 disc(pad[0].x,pad[0].y,R(),'#7fd6ff','#2b9ad1');disc(pad[1].x,pad[1].y,R(),'#ffd447','#d9a800');disc(puck.x,puck.y,PR(),'#17353a','#2a5a62');requestAnimationFrame(frame)}
document.querySelector('nav').addEventListener('click',e=>{const m=e.target.dataset.m;if(!m)return;solo=m==='1';score=[0,0];reset(0);on=true;$('menu').hidden=true});window.game={get puck(){return puck},get score(){return score},get on(){return on},get L(){return L},get B(){return B},get wide(){return wide}};requestAnimationFrame(frame);
}
