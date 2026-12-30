{
const $=i=>document.getElementById(i),c=$('c'),x=c.getContext('2d'),T=Math.PI*2,rnd=(a,b)=>a+Math.random()*(b-a),COL=['#ff5a6e','#ffd447','#5fd068','#ff9a1f','#b06be0','#ff7ab8'];
let W,H,D,S,m=null,b=[],bits=[],n=0,at=0,next=0,was=0,list=[],endT=0;
const size=()=>{D=Math.min(devicePixelRatio||1,2);W=innerWidth;H=innerHeight;S=Math.min(W,H);c.width=W*D;c.height=H*D};addEventListener('resize',size);size();
const label=()=>{$('top').textContent=!m?'':m==='free'?n+' popped':at<list.length?'Find '+list[at]:''};
function add(){const r=S*rnd(.085,.115);let t='';if(m&&m!=='free'){const near=list.slice(at,at+4),here=b.map(q=>q.t);t=!here.includes(list[at])?list[at]:near[Math.floor(Math.random()*near.length)]}
 let X=rnd(r,W-r);for(let i=0;i<8&&b.some(q=>q.y>H-r*2&&Math.abs(q.x-X)<r*2);i++)X=rnd(r,W-r);b.push({x:X,y:H+r*1.4,r,t,col:COL[Math.floor(Math.random()*6)],v:H*rnd(.11,.17),p:rnd(0,T),no:0})}
function start(k){m=k;n=at=0;b=[];next=0;list=k==='num'?Array.from({length:10},(_,i)=>String(i+1)):k==='abc'?[...'ABCDEFGHIJKLMNOPQRSTUVWXYZ']:[];endT=k==='free'?60:1e9;$('menu').hidden=true;label()}
function end(t,s){m=null;$('title').textContent=t;$('msg').textContent=s;$('menu').hidden=false;label()}
c.addEventListener('pointerdown',e=>{if(!m)return;for(let i=b.length-1;i>=0;i--){const q=b[i];if(Math.hypot((e.clientX-q.x),(e.clientY-q.y)/1.18)<q.r*1.12){if(m!=='free'&&q.t!==list[at]){q.no=.5;return}b.splice(i,1);for(let k=0;k<14;k++){const a=rnd(0,T),v=rnd(.2,.8)*S;bits.push({x:q.x,y:q.y,vx:Math.cos(a)*v,vy:Math.sin(a)*v,col:q.col,l:.6})}n++;at++;label();if(m!=='free'&&at===list.length)end('You did it!',m==='num'?'You counted to 10. Again?':'The whole alphabet! Again?');return}}});
function frame(t){const dt=Math.min(.034,(t-was)/1000||0);was=t;next-=dt;if(next<=0&&b.length<14){add();next=m?rnd(.35,.8):1.1}if(m){endT-=dt;if(endT<=0)end('Time’s up!',`You popped ${n} balloons. Again?`)}
 x.setTransform(D,0,0,D,0,0);x.fillStyle='#3aa4ec';x.fillRect(0,0,W,H);x.fillStyle='#62b9f3';for(const[X,Y,r]of[[.14,.3,.1],[.23,.27,.13],[.33,.31,.09],[.68,.16,.09],[.77,.13,.12],[.87,.17,.09]]){x.beginPath();x.arc(W*X,H*Y,S*r,0,T);x.fill()}
 x.fillStyle='#57b85a';x.beginPath();x.ellipse(W*.25,H*1.08,W*.5,H*.2,0,0,T);x.fill();x.fillStyle='#46a04c';x.beginPath();x.ellipse(W*.8,H*1.1,W*.5,H*.2,0,0,T);x.fill();
 for(const q of b){q.y-=q.v*dt;q.p+=dt*1.6;q.no=Math.max(0,q.no-dt);const X=q.x+Math.sin(q.p)*q.r*.12+(q.no?Math.sin(q.no*50)*q.r*.12:0);x.strokeStyle='#fff';x.lineWidth=3;x.beginPath();x.moveTo(X,q.y+q.r*1.2);x.quadraticCurveTo(X+q.r*.25*Math.sin(q.p),q.y+q.r*1.7,X,q.y+q.r*2.2);x.stroke();
  x.fillStyle=q.col;x.beginPath();x.ellipse(X,q.y,q.r,q.r*1.18,0,0,T);x.fill();x.beginPath();x.moveTo(X-q.r*.13,q.y+q.r*1.32);x.lineTo(X,q.y+q.r*1.12);x.lineTo(X+q.r*.13,q.y+q.r*1.32);x.fill();x.fillStyle='rgba(255,255,255,.5)';x.beginPath();x.ellipse(X-q.r*.4,q.y-q.r*.55,q.r*.14,q.r*.28,.5,0,T);x.fill();
  if(q.t){x.fillStyle='#17353a';x.font=`400 ${q.r}px 'Lilita One',sans-serif`;x.textAlign='center';x.textBaseline='middle';x.fillText(q.t,X,q.y+q.r*.06)}}
 b=b.filter(q=>q.y>-q.r*2.4);for(const d of bits){d.vy+=H*dt;d.x+=d.vx*dt;d.y+=d.vy*dt;d.l-=dt;x.globalAlpha=Math.max(0,d.l*1.6);x.fillStyle=d.col;x.fillRect(d.x,d.y,S*.018,S*.018)}x.globalAlpha=1;bits=bits.filter(d=>d.l>0);requestAnimationFrame(frame)}
document.querySelector('nav').addEventListener('click',e=>{const k=e.target.dataset.m;if(k)start(k)});window.game={get b(){return b},get want(){return list[at]},get n(){return n},get m(){return m}};requestAnimationFrame(frame);
}
