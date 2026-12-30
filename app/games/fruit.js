{
const $=i=>document.getElementById(i),c=$('c'),x=c.getContext('2d'),TAU=Math.PI*2,rnd=(a,b)=>a+Math.random()*(b-a);
const calm=matchMedia('(prefers-reduced-motion: reduce)').matches;
// skin, shade, light edge, flesh, core, rind; r is size; sx stretches it
const FRUIT={
 melon:{r:1.35,skin:'#2f9e44',shade:'#1f7a34',flesh:'#ff4d5e',core:'#ff7280',rind:'#e9f7c8',seeds:'#3a1420',juice:'#ff4d5e'},
 orange:{r:1,skin:'#ff9a1f',shade:'#e67a00',flesh:'#ffb648',core:'#ffe0a3',rind:'#fff1d0',wedges:1,juice:'#ffab2e'},
 apple:{r:1,skin:'#e5262f',shade:'#b81522',flesh:'#fff3cf',core:'#ffe6a6',rind:'#fff9e6',seeds:'#5a3019',leaf:1,juice:'#fff0c2'},
 lemon:{r:.88,sx:1.22,skin:'#ffdf3a',shade:'#e8bd10',flesh:'#fff08a',core:'#fffbd6',rind:'#fffdf0',wedges:1,juice:'#ffe94f'},
 kiwi:{r:.86,sx:1.1,skin:'#9a6b3c',shade:'#7a5029',flesh:'#8fd14a',core:'#f4f7d0',rind:'#7dbb3c',seeds:'#23301a',juice:'#8fd14a'},
 plum:{r:.84,skin:'#8a3ea8',shade:'#672a82',flesh:'#ffc05c',core:'#c26a2e',rind:'#f28a4b',leaf:1,juice:'#d45fb0'},
 coconut:{r:1.08,skin:'#7a4a2a',shade:'#5a3318',flesh:'#ffffff',core:'#dff1f3',rind:'#5a3318',husk:1,juice:'#ffffff'}},KINDS=Object.keys(FRUIT);
const Q=150,sprites={};
function sprite(k){
  if(sprites[k])return sprites[k];
  const f=FRUIT[k],s=document.createElement('canvas'),g=s.getContext('2d'),sx=f?.sx||1;s.width=s.height=Q*3;g.translate(Q*1.5,Q*1.5);
  if(k==='durian'){
    g.fillStyle='#6f7d1c';g.beginPath();for(let i=0;i<44;i++){const a=i/44*TAU,r=Q*(i%2?.93:1.2);g.lineTo(Math.cos(a)*r,Math.sin(a)*r)}g.fill();
    g.fillStyle='#a9b52f';g.beginPath();g.arc(0,0,Q*.95,0,TAU);g.fill();g.fillStyle='#c9d34f';
    for(let i=-3;i<4;i++)for(let j=-3;j<4;j++){const X=(i+(j&1?.5:0))*Q*.28,Y=j*Q*.27;if(Math.hypot(X,Y)<Q*.8){g.beginPath();g.moveTo(X-Q*.1,Y+Q*.07);g.lineTo(X,Y-Q*.11);g.lineTo(X+Q*.1,Y+Q*.07);g.fill()}}
    g.fillStyle='#fff';for(const d of[-1,1]){g.beginPath();g.arc(d*Q*.33,-Q*.05,Q*.23,0,TAU);g.fill()}
    g.fillStyle='#20260a';for(const d of[-1,1]){g.beginPath();g.arc(d*Q*.27,0,Q*.1,0,TAU);g.fill()}
    g.strokeStyle='#20260a';g.lineWidth=Q*.09;g.lineCap='round';g.beginPath();g.moveTo(-Q*.6,-Q*.42);g.lineTo(-Q*.14,-Q*.2);g.moveTo(Q*.6,-Q*.42);g.lineTo(Q*.14,-Q*.2);g.moveTo(-Q*.25,Q*.48);g.quadraticCurveTo(0,Q*.28,Q*.25,Q*.48);g.stroke();
    return sprites[k]=s;
  }
  g.save();g.beginPath();g.ellipse(0,0,Q*sx,Q,0,0,TAU);g.clip();
  g.fillStyle=f.shade;g.fillRect(-Q*2,-Q*2,Q*4,Q*4);g.fillStyle=f.skin;g.beginPath();g.ellipse(-Q*.12,-Q*.14,Q*sx*.98,Q*.96,0,0,TAU);g.fill();
  if(k==='melon'){g.strokeStyle='#176128';g.lineWidth=Q*.13;for(let i=-2;i<3;i++){g.beginPath();g.ellipse(0,0,Math.abs(i)*Q*.42+1,Q*1.05,0,i<0?Math.PI/2:-Math.PI/2,i<0?Math.PI*1.5:Math.PI/2);g.stroke()}}
  if(k==='orange'||k==='lemon'){g.fillStyle=f.shade;g.globalAlpha=.45;for(let i=0;i<46;i++){const a=i*2.4,r=Math.sqrt(i/46)*Q*.9;g.beginPath();g.arc(Math.cos(a)*r*sx,Math.sin(a)*r,Q*.018,0,TAU);g.fill()}g.globalAlpha=1}
  if(f.husk||k==='kiwi'){g.strokeStyle=f.husk?'#96633c':'#b98a58';g.lineWidth=Q*.022;for(let i=0;i<70;i++){const a=i*2.4,r=Math.sqrt(i/70)*Q*.95,X=Math.cos(a)*r*sx,Y=Math.sin(a)*r;g.beginPath();g.moveTo(X,Y);g.lineTo(X+Q*.1,Y+Q*.05);g.stroke()}}
  if(f.husk){g.fillStyle='#3b200e';for(const[X,Y]of[[-.2,-.5],[.16,-.52],[0,-.24]]){g.beginPath();g.arc(X*Q,Y*Q,Q*.09,0,TAU);g.fill()}}
  g.fillStyle='#fff';g.globalAlpha=.45;g.beginPath();g.ellipse(-Q*.45*sx,-Q*.5,Q*.24,Q*.12,-.7,0,TAU);g.fill();g.restore();
  if(f.leaf){g.strokeStyle='#5a3019';g.lineWidth=Q*.09;g.lineCap='round';g.beginPath();g.moveTo(0,-Q*.88);g.quadraticCurveTo(Q*.03,-Q*1.15,Q*.12,-Q*1.24);g.stroke();g.fillStyle='#4caf3a';g.beginPath();g.moveTo(Q*.08,-Q*1.05);g.quadraticCurveTo(Q*.32,-Q*1.4,Q*.66,-Q*1.16);g.quadraticCurveTo(Q*.38,-Q*.92,Q*.08,-Q*1.05);g.fill()}
  return sprites[k]=s;
}
let W=0,H=0,S=0,D=1,mode=null,left=0,next=0,items=[],halves=[],drops=[],splats=[],words=[],blades=new Map(),score=[0,0],shake=0,was=0,cut=0,calmUntil=0;
const best=saved;
function size(){D=Math.min(devicePixelRatio||1,2);W=innerWidth;H=innerHeight;S=Math.min(W,H*1.2);c.width=W*D;c.height=H*D}
addEventListener('resize',size);size();
const SET={little:{g:.5,r:.105,gap:[.75,1.2],many:1,bad:0,secs:60},classic:{g:.95,r:.07,gap:[.7,1.25],many:4,bad:.14,secs:60},two:{g:.8,r:.066,gap:[.65,1.1],many:2,bad:.08,secs:60}},IDLE={g:.5,r:.08,gap:[.5,1],many:1,bad:0};
function toss(set,side){
  const lo=side==null?0:side*W/2,w=side==null?W:W/2,bad=Math.random()<set.bad,k=bad?'durian':KINDS[Math.floor(Math.random()*KINDS.length)];
  const r=S*set.r*(bad?1:FRUIT[k].r),g=H*set.g,X=lo+rnd(r*1.2,Math.max(r*1.3,w-r*1.2)),up=Math.sqrt(2*g*H*rnd(.62,.92)),air=2*up/g;
  const to=lo+rnd(w*.2,w*.8);items.push({k,r,g,x:X,y:H+r,vx:(to-X)/air,vy:-up,a:rnd(0,TAU),va:rnd(-1.6,1.6),side});
}
function start(m){mode=m;left=SET[m].secs;next=.3;items=[];halves=[];score=[0,0];cut=0;$('menu').hidden=true;$('hud').hidden=false;$('n1').textContent=m==='two'?'Left':'Score';$('n2').textContent=m==='two'?'Right':'Best';paint()}
function stop(done){
  const m=mode;mode=null;$('menu').hidden=false;$('hud').hidden=true;calmUntil=performance.now()+700;
  if(!done){$('title').textContent='Fruit slice';$('msg').textContent='Swipe through the fruit. Leave the grumpy durian alone.';return}
  const[a,b]=score;let t,s;
  if(m==='two'){t=a===b?'A tie!':(a>b?'Left':'Right')+' wins!';s=`${Math.max(a,b)} to ${Math.min(a,b)}. Rematch?`}
  else{const top=a>(best[m]||0);if(top){best[m]=a;save()}t=top&&a?'New best!':'Time’s up!';s=`${a} points from ${cut} fruit. Play again?`}
  $('title').textContent=t;$('msg').textContent=s;
}
function paint(){$('s1').textContent=score[0];$('s2').textContent=mode==='two'?score[1]:Math.max(best[mode]||0,score[0]);$('time').textContent=Math.ceil(left)}
function slice(f,ang,b){
  const i=items.indexOf(f);if(i<0)return;items.splice(i,1);const p=f.side===1?1:0;
  if(f.k==='durian'){score[p]=Math.max(0,score[p]-5);say(f.x,f.y,'Ouch! −5','#ffd447');shake=calm?0:.4;burst(f.x,f.y,f.r,'#c9d34f');return}
  for(const s of[-1,1]){const n=ang+Math.PI/2;halves.push({...f,cut:ang,s,vx:f.vx+Math.cos(n)*s*S*.16,vy:Math.min(f.vy,0)*.5+Math.sin(n)*s*S*.16-S*.1,spin:0,vs:s*rnd(.8,2)})}
  burst(f.x,f.y,f.r,FRUIT[f.k].juice);
  if(mode){score[p]++;cut++;b.n=(b.n||0)+1;b.side=p;b.last=performance.now();b.at=[f.x,f.y]}
}
function combo(b){if(b.n>=3&&mode){score[b.side]+=b.n;say(...b.at,`${b.n} in one swipe! +${b.n}`,'#fff');paint()}b.n=0}
const say=(X,Y,t,col)=>words.push({x:Math.min(W-S*.2,Math.max(S*.2,X)),y:Math.max(S*.2,Y),t,col,life:1.1});
function burst(X,Y,r,col){for(let i=0;i<12;i++){const a=rnd(0,TAU),v=rnd(.15,.7)*S;drops.push({x:X,y:Y,vx:Math.cos(a)*v,vy:Math.sin(a)*v-S*.1,r:rnd(.05,.16)*r,col,life:rnd(.4,.8)})}
  splats.push({x:X,y:Y,col,life:2.4,b:Array.from({length:8},()=>[rnd(-1,1)*r*1.1,rnd(-1,1)*r*1.1,rnd(.1,.5)*r])});if(splats.length>16)splats.shift()}
function move(e){
  const b=blades.get(e.pointerId);if(!b)return;const X=e.clientX,Y=e.clientY,q=b.p[b.p.length-1],dx=X-q.x,dy=Y-q.y,L=Math.hypot(dx,dy);if(L<3)return;
  b.p.push({x:X,y:Y,t:performance.now()});if(b.p.length>18)b.p.shift();
  for(const f of[...items]){const t=Math.max(0,Math.min(1,((f.x-q.x)*dx+(f.y-q.y)*dy)/(L*L)));if(Math.hypot(q.x+dx*t-f.x,q.y+dy*t-f.y)<f.r*(f.k==='durian'?.85:1.08))slice(f,Math.atan2(dy,dx),b)}
  if(mode)paint();
}
c.addEventListener('pointerdown',e=>{blades.set(e.pointerId,{p:[{x:e.clientX,y:e.clientY,t:performance.now()}]});try{c.setPointerCapture(e.pointerId)}catch{}});
c.addEventListener('pointermove',move);
for(const n of['pointerup','pointercancel'])c.addEventListener(n,e=>{const b=blades.get(e.pointerId);if(b)combo(b);blades.delete(e.pointerId)});
document.querySelectorAll('[data-m]').forEach(b=>b.addEventListener('click',()=>{if(performance.now()>calmUntil)start(b.dataset.m)}));
$('quit').addEventListener('click',()=>stop(false));
function back(t){
  x.fillStyle='#0b6e74';x.fillRect(-40,-40,W+80,H+80);x.fillStyle='#0f7e83';const R=Math.hypot(W,H),o=calm?0:t*.00003;
  for(let i=0;i<14;i++){const a=i/14*TAU+o;x.beginPath();x.moveTo(W/2,H*1.05);x.arc(W/2,H*1.05,R*1.1,a,a+TAU/28);x.fill()}
  if(mode==='two'){x.fillStyle='#ffffff';x.globalAlpha=.5;for(let y=10;y<H;y+=44)x.fillRect(W/2-3,y,6,24);x.globalAlpha=1}
}
function half(h){
  const f=FRUIT[h.k],sx=f.sx||1,r=h.r;x.save();x.translate(h.x,h.y);x.rotate(h.cut+h.spin);
  x.save();x.beginPath();x.rect(-r*2,h.s<0?-r*2:0,r*4,r*2);x.clip();x.rotate(h.a-h.cut);x.drawImage(sprite(h.k),-r*1.5,-r*1.5,r*3,r*3);x.restore();
  const t=h.a-h.cut,w=r*Math.sqrt((sx*Math.cos(t))**2+Math.sin(t)**2),e=(m,col)=>{x.fillStyle=col;x.beginPath();x.ellipse(0,0,w*m,w*.36*m,0,0,TAU);x.fill()};
  e(1,f.rind);e(.9,f.flesh);
  if(f.wedges){x.strokeStyle=f.rind;x.lineWidth=r*.04;for(let i=0;i<8;i++){const a=i/8*TAU;x.beginPath();x.moveTo(0,0);x.lineTo(Math.cos(a)*w*.88,Math.sin(a)*w*.31);x.stroke()}}
  else e(h.k==='coconut'?.7:.3,f.core);
  if(f.seeds){x.fillStyle=f.seeds;const n=h.k==='apple'?4:12,m=h.k==='apple'?.2:h.k==='kiwi'?.45:.62;for(let i=0;i<n;i++){const a=(i+.5)/n*TAU;x.beginPath();x.ellipse(Math.cos(a)*w*m,Math.sin(a)*w*.36*m,r*.045,r*.025,a,0,TAU);x.fill()}}
  x.restore();
}
function frame(t){
  const dt=Math.min(.034,(t-was)/1000||0);was=t;const set=mode?SET[mode]:IDLE;
  if(mode){const b=Math.ceil(left);left-=dt;if(Math.ceil(left)!==b)paint();if(left<=0){for(const q of blades.values())combo(q);stop(true)}}
  next-=dt;if(next<=0){const rush=mode==='classic'?1-.35*(1-left/set.secs):1;next=rnd(...set.gap)*rush;const n=Math.ceil(Math.random()*set.many);for(let i=0;i<n;i++)if(mode==='two'){toss(set,0);toss(set,1)}else toss(set)}
  for(const l of[items,halves])for(const f of l){f.vy+=f.g*dt;f.x+=f.vx*dt;f.y+=f.vy*dt;if(l===items)f.a+=f.va*dt;else f.spin+=f.vs*dt}
  items=items.filter(f=>f.y<H+f.r*2||f.vy<0);halves=halves.filter(f=>f.y<H+f.r*2);
  for(const d of drops){d.vy+=H*dt;d.x+=d.vx*dt;d.y+=d.vy*dt;d.life-=dt}drops=drops.filter(d=>d.life>0);
  for(const l of[splats,words])for(const s of l)s.life-=dt;splats=splats.filter(s=>s.life>0);words=words.filter(s=>s.life>0);shake=Math.max(0,shake-dt);
  x.setTransform(D,0,0,D,shake?rnd(-1,1)*shake*30:0,shake?rnd(-1,1)*shake*30:0);back(t);
  for(const s of splats){x.globalAlpha=Math.min(.38,s.life*.25);x.fillStyle=s.col;for(const[X,Y,r]of s.b){x.beginPath();x.arc(s.x+X,s.y+Y,r,0,TAU);x.fill()}}x.globalAlpha=1;
  for(const h of halves)half(h);
  for(const f of items){x.save();x.translate(f.x,f.y);x.rotate(f.a);x.drawImage(sprite(f.k),-f.r*1.5,-f.r*1.5,f.r*3,f.r*3);x.restore()}
  for(const d of drops){x.globalAlpha=Math.min(1,d.life*3);x.fillStyle=d.col;x.beginPath();x.arc(d.x,d.y,d.r,0,TAU);x.fill()}x.globalAlpha=1;
  const now=performance.now();x.lineCap='round';x.strokeStyle='#fff';
  for(const b of blades.values()){if(b.n&&now-b.last>350)combo(b);while(b.p.length>1&&now-b.p[0].t>140)b.p.shift();for(let i=1;i<b.p.length;i++){x.lineWidth=S*.018*i/b.p.length+1;x.beginPath();x.moveTo(b.p[i-1].x,b.p[i-1].y);x.lineTo(b.p[i].x,b.p[i].y);x.stroke()}}
  x.textAlign='center';for(const w of words){x.globalAlpha=Math.min(1,w.life*2);x.font=`400 ${Math.round(S*.06)}px 'Lilita One',sans-serif`;x.lineWidth=S*.012;x.strokeStyle='#084e53';x.strokeText(w.t,w.x,w.y-(1.1-w.life)*S*.06);x.fillStyle=w.col;x.fillText(w.t,w.x,w.y-(1.1-w.life)*S*.06)}x.globalAlpha=1;
  requestAnimationFrame(frame);
}
window.game={get items(){return items},get score(){return score},get mode(){return mode},end(){left=.01}};
for(let i=0;i<3;i++)toss(IDLE);requestAnimationFrame(frame);
}
