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
from urllib.parse import urlparse

import pillow_heif
from PIL import Image, ImageFilter, ImageOps

from .net import FetchError, fetch, load_json, save

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = 120_000_000
log = logging.getLogger("frame.photos")
KINDS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
SAMPLES = Path(__file__).parent / "sample_photos"
VIDEO = "76647426"  # Google marks videos with this field


def album_items(page):
    """[(id, address, w, h)] from a shared album page, without videos, and whether the album goes on past them."""
    for block in re.finditer(r"AF_initDataCallback\(\{key: 'ds:\d+'.*?data:(\[.*?\]), sideChannel: \{\}\}\);", page, re.S):
        try:
            data = json.loads(block[1])
            rows = data[1]
            if not (isinstance(rows, list) and rows and str(rows[0][0]).startswith("AF1Q")):
                continue
        except (ValueError, IndexError, TypeError, KeyError):
            continue
        out = []
        for row in rows:
            try:
                url, w, h = row[1][:3]
                extra = row[-1] if isinstance(row[-1], dict) else {}
                if VIDEO not in extra and (urlparse(url).hostname or "").endswith(".googleusercontent.com"):
                    out.append((row[0], url, w, h))
            except (IndexError, TypeError, ValueError):
                continue
        return out, bool(len(data) > 2 and data[2])
    raise FetchError("no photos found at the album link; check that link sharing is on")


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


def arrange(photos, seed):
    """Slides in a fresh order each day: tall photos in pairs, a leftover one on a blurred backdrop."""
    order = sorted(photos)
    random.Random(seed).shuffle(order)
    slides, waiting = [], None
    for key, w, h in order:
        if h > w:
            if waiting is None:
                waiting = len(slides)
                slides.append({"photos": [key], "blur": True})
            else:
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

    def _sync(self, source, wanted, load):
        """wanted: {key: what to load}. Adds what is new, then forgets what is gone."""
        have = self._have(source)
        problems = 0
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
            self.store.x("INSERT INTO photos VALUES(?,?,?,?) ON CONFLICT(key) DO UPDATE SET source=excluded.source,w=excluded.w,h=excluded.h", key, source, w, h, rev="photos")
        gone = set(have) - set(wanted)
        for key in gone:
            self.store.x("DELETE FROM photos WHERE key=? AND source=?", key, source, rev="photos")

    def scan_folders(self):
        ok = True
        for source, root in self.sources:
            wanted, broken = {}, []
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
                    wanted[hashlib.sha256(tag.encode()).hexdigest()[:24]] = path
            had = [r for r in self._have(source).values() if r["w"]]
            if broken or (not wanted and had):
                # An unplugged drive looks just like an empty folder, so keep the saved copies.
                self.state[source] = "the folder is empty or cannot be read; showing saved copies" if had else "the folder cannot be read"
                ok = False
                continue
            self._sync(source, wanted, lambda p: p)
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
                page, _ = fetch(url)
                items, more = album_items(page.decode("utf-8", "replace"))
                self._sync(source, {hashlib.sha256(i.encode()).hexdigest()[:24]: u for i, u, _, _ in items}, lambda u: io.BytesIO(fetch(u + "=w2048-h2048")[0]))
                self.state[source] = "showing the first 300 items only" if more else None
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

    def slides(self, day: dt.date):
        rows = self.store.q("SELECT * FROM photos WHERE w>0")
        real = [r for r in rows if r["source"] != "samples"]
        return arrange([(r["key"], r["w"], r["h"]) for r in real or rows], day.isoformat())

    def status(self):
        out = [{"name": "Google Photos album" + (f" {i + 1}" if len(self.albums) > 1 else ""), "fetched": self.album_times.get(s), "error": self.state.get(s)} for i, (s, _) in enumerate(self.albums)]
        out += [{"name": "Photo folder", "fetched": None, "error": self.state[s]} for s, _ in self.sources if self.state.get(s)]
        return out
