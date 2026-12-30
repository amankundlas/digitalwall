// The game falls back to this when a browser has no storage; here it is kept by the wall instead.
fakeStorage._data = saved;
fakeStorage.setItem = function (id, val) { saved[id] = String(val); save(); };
fakeStorage.removeItem = function (id) { delete saved[id]; save(); };
