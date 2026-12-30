"""Finds photos, makes screen-sized copies in the cache, and arranges them into slides. Originals are only ever read."""
import datetime as dt
import hashlib
import io
import json
import logging
import os
import random
import re
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pillow_heif
from PIL import Image, ImageFilter, ImageOps

from .net import FetchError, fetch, load_json, save

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = 120_000_000
log = logging.getLogger("frame.photos")
KINDS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
SAMPLES = Path(__file__).parent / "sample_photos"
VIDEO = "76647426"  # Google marks videos with this field
MORE = "https://photos.google.com/_/PhotosUi/data/batchexecute"  # what the album page itself calls as you scroll
PAGES = 20  # of 300 items
ORDERS = ("mixed", "recent", "newest", "oldest")


def read_rows(data):
    """[(id, address, w, h, when it was taken)] without videos, and the token for the next page, or None at the end."""
    out = []
    for row in data[1] or []:
        try:
            url, w, h = row[1][:3]
            extra = row[-1] if isinstance(row[-1], dict) else {}
            if VIDEO not in extra and (urlparse(url).hostname or "").endswith(".googleusercontent.com"):
                out.append((row[0], url, w, h, row[2] // 1000 if isinstance(row[2], int) else 0))
        except (IndexError, TypeError, ValueError):
            continue
    return out, (data[2] if len(data) > 2 else None) or None


def album_items(page):
    """The first items on a shared album page, and the token for the next ones."""
    for block in re.finditer(r"AF_initDataCallback\(\{key: 'ds:\d+'.*?data:(\[.*?\]), sideChannel: \{\}\}\);", page, re.S):
        try:
            data = json.loads(block[1])
            rows = data[1]
            if not (isinstance(rows, list) and rows and str(rows[0][0]).startswith("AF1Q")):
                continue
        except (ValueError, IndexError, TypeError, KeyError):
            continue
        return read_rows(data)
    raise FetchError("no photos found at the album link; check that link sharing is on")


def album_more(address, token):
    """The next page of an album. address: where the album link led."""
    u = urlparse(address)
    key = parse_qs(u.query).get("key", [None])[0]
    ask = json.dumps([u.path.rstrip("/").split("/")[-1], token, None, key])
    body, _ = fetch(MORE, "POST", params={"rpcids": "snAcKc"}, data={"f.req": json.dumps([[["snAcKc", ask, None, "generic"]]])})
    try:
        for text in body.decode("utf-8", "replace").splitlines():
            if text.startswith("[["):
                for part in json.loads(text):
                    if part[:2] == ["wrb.fr", "snAcKc"] and part[2]:
                        data = json.loads(part[2])
                        if data[1]:  # nothing at all here means something went wrong
                            return read_rows(data)
    except (ValueError, IndexError, TypeError, KeyError):
        pass
    raise FetchError("the rest of the album could not be read")


def render(source, target: Path):
    """One screen-sized JPEG plus a tiny blurred backdrop. Returns its size."""
    with Image.open(source) as im:
        im.draft("RGB", (2600, 2600))  # decodes big JPEGs small, which saves a lot of memory
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, "#1E1B24"), im)
        im = im.convert("RGB")
        w, h = im.size
        if w < 40 or h < 40:
            raise ValueError("too small")
        # Enough pixels to cover the screen: full width for wide photos, half for tall ones.
        scale = min(1, max(1920 / w, 1080 / h) if w >= h else max(960 / w, 1080 / h), 2880 / max(w, h))
        if scale < 1:
            im = im.resize((round(w * scale), round(h * scale)), Image.Resampling.LANCZOS, reducing_gap=2)
        out = io.BytesIO()
        im.save(out, "JPEG", quality=84, optimize=True, progressive=False)
        soft = im.copy()
        soft.thumbnail((240, 240))
        soft = soft.filter(ImageFilter.GaussianBlur(9)).point(lambda v: int(v * 0.62))
        blur = io.BytesIO()
        soft.save(blur, "JPEG", quality=70)
    save(target.with_name(target.name + "-blur.jpg"), blur.getvalue())
    save(target.with_name(target.name + ".jpg"), out.getvalue())
    return im.size


def in_order(photos, seed, how="mixed"):
    """photos: [(key, w, h, taken)]. A fresh mix each day, by date, or mostly recent ones with older ones between."""
    if how in ("newest", "oldest"):
        return sorted(photos, key=lambda p: (p[3], p[0]), reverse=how == "newest")
    mix = random.Random(seed)
    if how == "recent":
        by_date = sorted(photos, key=lambda p: (p[3], p[0]), reverse=True)
        new = max(20, min(100, len(by_date) // 8))
        recent, older = by_date[:new], by_date[new:]
        mix.shuffle(recent)
        mix.shuffle(older)
        if older:  # two recent ones, then an older one, until every older one has been seen
            return [p for i, old in enumerate(older) for p in (recent[2 * i % new], recent[(2 * i + 1) % new], old)]
        return recent
    order = sorted(photos)
    mix.shuffle(order)
    return order


def arrange(photos, seed, how="mixed"):
    """Slides: tall photos in pairs, a leftover one on a blurred backdrop."""
    order = [p[:3] for p in in_order([(*p, 0)[:4] for p in photos], seed, how)]
    slides, waiting = [], None
    for key, w, h in order:
        if h > w:
            if waiting is None:
                waiting = len(slides)
                slides.append({"photos": [key], "blur": True})
            elif slides[waiting]["photos"] != [key]:  # never beside itself
                slides[waiting] = {"photos": [*slides[waiting]["photos"], key], "blur": False}
                waiting = None
        else:
            slides.append({"photos": [key], "blur": w > h * 2.1})
    return slides


class Photos:
    def __init__(self, cfg, store):
        self.cfg, self.store = cfg, store
        self.cache = cfg["data"] / "cache" / "photos"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.sources = [("samples", SAMPLES)] if cfg["demo"] else [(f"folder:{f}", Path(f)) for f in cfg["photos"]["folders"]]
        self.albums = [("album:" + hashlib.sha256(u.encode()).hexdigest()[:16], u) for u in cfg["photos"]["album_urls"]]
        self.state = {}
        self.notes = cfg["data"] / "cache" / "albums.json"
        self.album_times = load_json(self.notes) or {}
        # A source taken out of the settings should stop showing at once.
        known = {s for s, _ in self.sources + self.albums} | {"samples"}
        for row in store.q("SELECT DISTINCT source FROM photos"):
            if row["source"] not in known:
                store.x("DELETE FROM photos WHERE source=?", row["source"])

    def _have(self, source):
        return {r["key"]: r for r in self.store.q("SELECT * FROM photos WHERE source=?", source)}

    def _sync(self, source, wanted, load, whole=True, taken=None):
        """wanted: {key: what to load}. Adds what is new, then forgets what is gone, unless the list is not whole."""
        have = self._have(source)
        problems, taken = 0, taken or {}
        for key in wanted:
            if key in have and have[key]["taken"] != taken.get(key, 0):
                self.store.x("UPDATE photos SET taken=? WHERE key=?", taken.get(key, 0), key, rev="photos")
        for key, item in wanted.items():
            if key in have and (have[key]["w"] == 0 or (self.cache / f"{key}.jpg").exists()):
                continue
            try:
                w, h = render(load(item), self.cache / key)
            except FetchError:
                problems += 1  # try again next time
                if problems >= 5:
                    raise
                continue
            except Exception as e:  # a damaged or odd file must never stop the rest
                log.warning("Skipped one photo that could not be opened (%s).", type(e).__name__)
                w = h = 0
            self.store.x("INSERT INTO photos(key,source,w,h,taken) VALUES(?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET source=excluded.source,w=excluded.w,h=excluded.h,taken=excluded.taken", key, source, w, h, taken.get(key, 0), rev="photos")
        gone = set(have) - set(wanted) if whole else ()
        for key in gone:
            self.store.x("DELETE FROM photos WHERE key=? AND source=?", key, source, rev="photos")

    def scan_folders(self):
        ok = True
        for source, root in self.sources:
            wanted, broken, dates = {}, [], {}
            for base, dirs, files in os.walk(root, onerror=broken.append):
                dirs[:] = sorted(d for d in dirs if not d.startswith((".", "@")))
                for name in sorted(files):
                    path = Path(base) / name
                    if path.suffix.lower() not in KINDS or name.startswith("."):
                        continue
                    try:
                        st = path.stat()
                    except OSError:
                        continue
                    tag = f"{source}\n{path.relative_to(root)}\n{st.st_size}\n{st.st_mtime_ns}"
                    key = hashlib.sha256(tag.encode()).hexdigest()[:24]
                    wanted[key], dates[key] = path, int(st.st_mtime)
            had = [r for r in self._have(source).values() if r["w"]]
            if broken or (not wanted and had):
                # An unplugged drive looks just like an empty folder, so keep the saved copies.
                self.state[source] = "the folder is empty or cannot be read; showing saved copies" if had else "the folder cannot be read"
                ok = False
                continue
            self._sync(source, wanted, lambda p: p, taken=dates)
            self.state[source] = None
        if not any(r["w"] for r in self.store.q("SELECT w FROM photos WHERE source<>'samples'")) and not self.cfg["demo"]:
            self._sync("samples", {hashlib.sha256(p.name.encode()).hexdigest()[:24]: p for p in sorted(SAMPLES.glob("*.jpg"))}, lambda p: p)
        self._tidy()
        return ok

    def scan_albums(self):
        ok = True
        for source, url in self.albums:
            try:
                host = urlparse(url).hostname or ""
                if not url.startswith("https://") or host not in ("photos.app.goo.gl", "photos.google.com"):
                    raise FetchError("the album link in .env is not a Google Photos link")
                page, reply = fetch(url)
                items, token = album_items(page.decode("utf-8", "replace"))
                cut = None
                try:
                    for _ in range(PAGES - 1):
                        if not token:
                            break
                        more, token = album_more(reply.url, token)
                        items += more
                except FetchError as e:
                    log.warning("Only part of the Google Photos album was read: %s.", e)
                    cut = "only part of the album could be read; showing saved photos too"
                name = lambda i: hashlib.sha256(i.encode()).hexdigest()[:24]
                self._sync(source, {name(i[0]): i[1] for i in items}, lambda u: io.BytesIO(fetch(u + "=w2048-h2048")[0]), whole=not cut, taken={name(i[0]): i[4] for i in items})
                self.state[source] = cut or (f"showing the first {PAGES * 300} items only" if token else None)
                self.album_times[source] = time.time()
                save(self.notes, json.dumps(self.album_times).encode())
            except FetchError as e:
                log.warning("Google Photos album not updated: %s. Showing saved photos.", e)
                self.state[source], ok = str(e), False
        self._tidy()
        return ok

    def _tidy(self):
        """Removes cache copies (never originals) that no photo uses any more."""
        with self.lock:
            real = [r for r in self.store.q("SELECT key FROM photos WHERE source<>'samples' AND w>0")]
            if real and not self.cfg["demo"]:
                self.store.x("DELETE FROM photos WHERE source='samples'")
            keep = {r["key"] for r in self.store.q("SELECT key FROM photos")}
            for f in self.cache.glob("*.jpg"):
                if f.name.split(".")[0].removesuffix("-blur") not in keep and time.time() - f.stat().st_mtime > 3600:
                    f.unlink(missing_ok=True)

    def slides(self, day: dt.date, how="mixed"):
        rows = self.store.q("SELECT * FROM photos WHERE w>0")
        real = [r for r in rows if r["source"] != "samples"]
        return arrange([(r["key"], r["w"], r["h"], r["taken"]) for r in real or rows], day.isoformat(), how)

    def status(self):
        out = [{"name": "Google Photos album" + (f" {i + 1}" if len(self.albums) > 1 else ""), "fetched": self.album_times.get(s), "error": self.state.get(s)} for i, (s, _) in enumerate(self.albums)]
        out += [{"name": "Photo folder", "fetched": None, "error": self.state[s]} for s, _ in self.sources if self.state.get(s)]
        return out
