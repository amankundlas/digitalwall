"""Everything the family types in: lists, chores, stars, meals and frame-only events (SQLite)."""
import datetime as dt
import json
import os
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, list TEXT NOT NULL, section TEXT NOT NULL DEFAULT '', name TEXT NOT NULL, qty TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS history(list TEXT, name TEXT, uses INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(list, name));
CREATE TABLE IF NOT EXISTS chores(id INTEGER PRIMARY KEY, who TEXT NOT NULL, part TEXT NOT NULL, name TEXT NOT NULL, repeat TEXT NOT NULL, start TEXT NOT NULL, removed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS chore_done(chore INTEGER NOT NULL, day TEXT NOT NULL, who TEXT NOT NULL, PRIMARY KEY(chore, day));
CREATE TABLE IF NOT EXISTS redeemed(id INTEGER PRIMARY KEY, who TEXT NOT NULL, stars INTEGER NOT NULL, day TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meals(day TEXT NOT NULL, slot TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY(day, slot));
CREATE TABLE IF NOT EXISTS dishes(name TEXT PRIMARY KEY, ingredients TEXT NOT NULL DEFAULT '[]', uses INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, cal TEXT NOT NULL, uid TEXT NOT NULL, recurrence_id TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, start TEXT NOT NULL, minutes INTEGER NOT NULL, all_day INTEGER NOT NULL, rrule TEXT NOT NULL DEFAULT '', UNIQUE(cal, uid, recurrence_id));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS photos(key TEXT PRIMARY KEY, source TEXT NOT NULL, w INTEGER NOT NULL, h INTEGER NOT NULL, taken INTEGER NOT NULL DEFAULT 0);
"""

AISLES = {
    "Produce": "apple banana orange lemon lime grape berry berries strawberr blueberr raspberr avocado tomato potato onion garlic ginger carrot celery lettuce spinach kale salad cucumber pepper broccoli cauliflower mushroom zucchini squash corn cilantro parsley basil rosemary herb pear peach plum mango melon pineapple cabbage green beans fruit vegetable",
    "Dairy and eggs": "milk egg butter cheese yogurt yoghurt cream parmesan mozzarella cheddar",
    "Meat and fish": "beef chicken pork turkey ham bacon sausage steak fish salmon tuna shrimp meat lamb",
    "Bakery": "bread bagel bun roll tortilla muffin croissant pita",
    "Frozen": "frozen ice cream popsicle",
    "Household": "paper towel toilet soap detergent dishwasher trash bag foil sponge shampoo toothpaste tissue battery batteries wipes",
    "Pantry": "rice pasta spaghetti noodle flour sugar salt oil vinegar sauce salsa bean cereal oat coffee tea juice water soda snack chip cracker cookie nut peanut jam honey syrup spice soup broth taco mix breadcrumb peas",
}


def aisle(name):
    low = name.lower()
    if "ice cream" in low or "frozen" in low:
        return "Frozen"
    if any(x in low for x in ("peanut butter", "almond butter", "coconut milk", "tomato sauce", "potato chip", "apple sauce", "applesauce", "orange juice", "apple juice")):
        return "Pantry"
    best = ("Other", 0)
    for section, words in AISLES.items():
        for word in words.split():
            # the last match wins ("chicken broth" is broth), then the longest word
            at = low.rfind(word)
            if at >= 0 and at + len(word) > best[1]:
                best = (section, at + len(word))
    return best[0]


class Store:
    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.folder, self.path = folder, folder / "frame.db"
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        if "taken" not in {r["name"] for r in self.db.execute("PRAGMA table_info(photos)")}:  # made before photos had dates
            self.db.execute("ALTER TABLE photos ADD COLUMN taken INTEGER NOT NULL DEFAULT 0")
        self.db.commit()
        self.revs = {}

    def q(self, sql, *args):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def x(self, sql, *args, rev=None):
        with self.lock, self.db:
            cur = self.db.execute(sql, args)
        if rev:
            self.bump(rev)
        return cur

    def bump(self, rev):
        with self.lock:
            self.revs[rev] = self.revs.get(rev, 0) + 1

    # --- settings
    def settings(self):
        return {r["key"]: json.loads(r["value"]) for r in self.q("SELECT * FROM settings")}

    def set(self, key, value):
        self.x("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value), rev="settings")

    # --- lists
    def add_item(self, list_, text, section=None):
        name, _, qty = text.partition(",")
        name, qty = name.strip(), qty.strip()
        if not name:
            raise ValueError("Type a name first.")
        name = name[0].upper() + name[1:]
        same = self.q("SELECT id FROM items WHERE list=? AND done=0 AND lower(name)=lower(?)", list_, name)
        if same:
            if qty:
                self.x("UPDATE items SET qty=? WHERE id=?", qty, same[0]["id"], rev="lists")
            return
        self.x("INSERT INTO items(list,section,name,qty) VALUES(?,?,?,?)", list_, section if section is not None else aisle(name), name, qty)
        self.x("INSERT INTO history(list,name) VALUES(?,?) ON CONFLICT DO UPDATE SET uses=uses+1", list_, name, rev="lists")

    def lists(self, names):
        rows = self.q("SELECT * FROM items ORDER BY id")
        order = [*AISLES, "Other"]
        rank = {s: i for i, s in enumerate(order)}
        out = []
        for i, n in enumerate(names):
            mine = [r for r in rows if r["list"] == n]
            active = {r["name"].lower() for r in mine if not r["done"]}
            often = [h["name"] for h in self.q("SELECT name FROM history WHERE list=? ORDER BY uses DESC, name LIMIT 24", n) if h["name"].lower() not in active][:7]
            if i == 0:
                mine.sort(key=lambda r: (rank.get(r["section"], 99), r["id"]))
            out.append({"name": n, "items": mine, "often": often})
        return out

    # --- chores
    def chores(self, today: dt.date, people):
        day, out = today.isoformat(), []
        done = {(r["chore"], r["day"]) for r in self.q("SELECT chore, day FROM chore_done")}
        for c in self.q("SELECT * FROM chores WHERE removed=0 ORDER BY id"):
            start = dt.date.fromisoformat(c["start"])
            if start > today:
                continue
            if c["repeat"] == "once":
                past = [d for (i, d) in done if i == c["id"]]
                if past and day not in past:
                    continue
            elif c["repeat"] == "weekdays" and today.weekday() > 4 or c["repeat"] == "weekly" and start.weekday() != today.weekday():
                continue
            out.append({**c, "done": (c["id"], day) in done})
        stars = {}
        for p in people:
            n = p["name"]
            earned = self.q("SELECT count(*) n FROM chore_done WHERE who=?", n)[0]["n"]
            spent = self.q("SELECT coalesce(sum(stars),0) n FROM redeemed WHERE who=?", n)[0]["n"]
            stars[n] = earned - spent
        return {"day": day, "chores": out, "stars": stars}

    def tick_chore(self, cid, today, done):
        row = self.q("SELECT * FROM chores WHERE id=? AND removed=0", cid)
        if not row:
            raise LookupError
        if done:
            self.x("INSERT OR IGNORE INTO chore_done VALUES(?,?,?)", cid, today.isoformat(), row[0]["who"], rev="chores")
        else:
            self.x("DELETE FROM chore_done WHERE chore=? AND day=?", cid, today.isoformat(), rev="chores")

    # --- meals
    def meals(self, start: dt.date, days=7):
        end = start + dt.timedelta(days=days)
        out = {(start + dt.timedelta(days=i)).isoformat(): {} for i in range(days)}
        for r in self.q("SELECT * FROM meals WHERE day>=? AND day<?", start.isoformat(), end.isoformat()):
            out[r["day"]][r["slot"]] = r["name"]
        dishes = {r["name"]: json.loads(r["ingredients"]) for r in self.q("SELECT * FROM dishes")}
        often = [r["name"] for r in self.q("SELECT name FROM dishes WHERE uses>0 ORDER BY uses DESC, name LIMIT 7")]
        return {"days": out, "dishes": dishes, "often": often}

    def set_meal(self, day, slot, name):
        if not name:
            self.x("DELETE FROM meals WHERE day=? AND slot=?", day, slot, rev="meals")
            return
        self.x("INSERT INTO meals VALUES(?,?,?) ON CONFLICT(day,slot) DO UPDATE SET name=excluded.name", day, slot, name)
        self.x("INSERT INTO dishes(name,uses) VALUES(?,1) ON CONFLICT(name) DO UPDATE SET uses=uses+1", name, rev="meals")

    def set_ingredients(self, name, items):
        self.x("INSERT INTO dishes(name,ingredients) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET ingredients=excluded.ingredients", name, json.dumps(items), rev="meals")

    # --- backup
    def backup(self, today: dt.date, keep=14):
        folder = self.folder / "backups"
        folder.mkdir(exist_ok=True)
        target = folder / f"frame-{today.isoformat()}.db"
        if not target.exists():
            part = target.with_suffix(".part")
            part.unlink(missing_ok=True)
            copy = sqlite3.connect(part)
            with self.lock:
                self.db.backup(copy)
            copy.close()
            os.replace(part, target)
        for old in sorted(folder.glob("frame-*.db"))[:-keep]:
            old.unlink()
