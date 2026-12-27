import hashlib
import json
import os

import pytest
from PIL import Image

from app import photos
from app.net import FetchError
from app.photos import Photos, album_items, arrange, render
from app.store import Store


def photo(path, size, orientation=None, color="red", **kw):
    im = Image.new("RGB", size, color)
    exif = Image.Exif()
    if orientation:
        exif[274] = orientation
    im.save(path, exif=exif, **kw)


def fingerprint(folder):
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in folder.iterdir()}


@pytest.mark.parametrize("orientation,upright", [(1, (1600, 1067)), (6, (960, 1440)), (8, (960, 1440)), (3, (1600, 1067))])
def test_rotation_is_applied(tmp_path, orientation, upright):
    photo(tmp_path / "a.jpg", (1600, 1067) if orientation in (1, 3) else (3000, 2000), orientation)
    w, h = render(tmp_path / "a.jpg", tmp_path / "out")
    assert abs(w - upright[0]) <= 2 and abs(h - upright[1]) <= 2
    with Image.open(tmp_path / "out.jpg") as im:
        assert im.size == (w, h) and im.getexif().get(274) in (None, 1)


def test_which_way_is_up(tmp_path):
    im = Image.new("RGB", (400, 200), "blue")
    im.paste("red", (0, 0, 200, 200))  # stored sideways: left half red
    exif = Image.Exif()
    exif[274] = 6  # turn clockwise, so left becomes top
    im.save(tmp_path / "a.jpg", exif=exif, quality=95)
    render(tmp_path / "a.jpg", tmp_path / "out")
    with Image.open(tmp_path / "out.jpg") as out:
        r, _, b = out.getpixel((100, 20))
        assert out.size == (200, 400) and r > 200 > b


def test_heic_and_transparent_png(tmp_path):
    photo(tmp_path / "a.heic", (1200, 800))
    Image.new("RGBA", (500, 500), (0, 0, 0, 0)).save(tmp_path / "b.png")
    assert render(tmp_path / "a.heic", tmp_path / "x") == (1200, 800)
    assert render(tmp_path / "b.png", tmp_path / "y") == (500, 500)


def test_tall_photos_pair_up_and_the_last_one_gets_a_backdrop():
    slides = arrange([("a", 2, 3), ("b", 2, 3), ("c", 2, 3), ("d", 3, 2), ("e", 9, 2)], "seed")
    assert sorted(k for s in slides for k in s["photos"]) == list("abcde")
    tall = [s for s in slides if s["photos"][0] in "abc"]
    assert sorted(len(s["photos"]) for s in tall) == [1, 2] and [s["blur"] for s in tall if len(s["photos"]) == 1] == [True]
    assert next(s for s in slides if s["photos"] == ["e"])["blur"]


def test_folder_is_only_read_and_survives_bad_files_and_an_unplugged_drive(make_cfg, tmp_path):
    folder = tmp_path / "pics"
    folder.mkdir()
    photo(folder / "one.jpg", (900, 600))
    photo(folder / "two.jpg", (600, 900))
    (folder / "broken.jpg").write_bytes(b"not a photo")
    (folder / "clip.mov").write_bytes(b"video")
    before = fingerprint(folder)
    os.chmod(folder, 0o555)
    cfg = make_cfg(f"demo: false\nphotos: {{folders: ['{folder}']}}\n")
    store = Store(cfg["data"])
    p = Photos(cfg, store)
    assert p.scan_folders()
    assert len(p.slides(__import__("datetime").date(2026, 1, 1))) == 2
    assert fingerprint(folder) == before
    os.chmod(folder, 0o755)
    folder.rename(tmp_path / "gone")
    folder.mkdir()
    again = Photos(cfg, store)
    assert not again.scan_folders() and len(again.slides(__import__("datetime").date(2026, 1, 1))) == 2
    assert "saved copies" in again.status()[0]["error"]


def test_samples_show_until_there_are_real_photos(make_cfg, tmp_path):
    import datetime as dt
    folder = tmp_path / "pics"
    folder.mkdir()
    cfg = make_cfg(f"demo: false\nphotos: {{folders: ['{folder}']}}\n")
    p = Photos(cfg, Store(cfg["data"]))
    p.scan_folders()
    assert len(p.slides(dt.date(2026, 1, 1))) > 3
    photo(folder / "one.jpg", (900, 600))
    p.scan_folders()
    assert len(p.slides(dt.date(2026, 1, 1))) == 1


def page(items, token=""):
    return f"<script>AF_initDataCallback({{key: 'ds:1', hash: '2', data:{json.dumps([None, items, token])}, sideChannel: {{}}}});</script>"


def item(n, host="lh3.googleusercontent.com", video=False):
    return [f"AF1Qip{n}", [f"https://{host}/pw/{n}", 1200, 800, None], 1, {"15": 1, **({"76647426": [1]} if video else {})}]


def test_album_page_skips_videos_and_other_hosts():
    items, more = album_items(page([item(1), item(2, video=True), item(3, host="evil.example")], "next"))
    assert [i[0] for i in items] == ["AF1Qip1"] and more
    with pytest.raises(FetchError):
        album_items("<html>changed</html>")


def test_album_keeps_photos_when_google_changes_its_page(make_cfg, monkeypatch, tmp_path):
    import datetime as dt
    photo(tmp_path / "g.jpg", (1200, 800))
    answer = {"page": page([item(1), item(2)]).encode()}
    monkeypatch.setattr(photos, "fetch", lambda url, **k: ((tmp_path / "g.jpg").read_bytes() if "googleusercontent" in url else answer["page"], None))
    cfg = make_cfg("demo: false\nphotos: {folders: [], google_albums: [ALBUM]}\n", ALBUM="https://photos.app.goo.gl/secret")
    p = Photos(cfg, Store(cfg["data"]))
    assert p.scan_albums() and len(p.slides(dt.date(2026, 1, 1))) == 2
    answer["page"] = b"<html>new design</html>"
    assert not p.scan_albums() and len(p.slides(dt.date(2026, 1, 1))) == 2
    assert "secret" not in str(p.status())
    answer["page"] = page([item(2)]).encode()  # removed from the album, so gone from the frame
    assert p.scan_albums() and len(p.slides(dt.date(2026, 1, 1))) == 1
