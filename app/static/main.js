// A narrow window gets the phone page, anything else the wall screen. ?phone and ?wall force one.
const q = new URLSearchParams(location.search);
const phone = q.has('phone') || (!q.has('wall') && Math.min(innerWidth, screen.width) < 700);
document.body.className = phone ? 'phone' : 'wall';
import(phone ? './phone.js' : './wall.js');
