// Shared by every game. Games run in a sandbox with no storage and no way to reach the wall's own data,
// so what they want kept comes in through the frame's name and goes out as a message.
var saved = {};
try { saved = JSON.parse(window.name) || {}; } catch { /* first time */ }
function save() { parent.postMessage({ save: JSON.stringify(saved) }, '*'); }
for (const e of ['pointerdown', 'pointerup', 'keydown']) addEventListener(e, () => parent.postMessage('touched', '*'), true);
addEventListener('contextmenu', (e) => e.preventDefault());
