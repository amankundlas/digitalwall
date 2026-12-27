"""Outgoing requests. Error text never includes the address, because calendar links are secrets."""
import json
import os
import time
from pathlib import Path

import requests

HEADERS = {"User-Agent": "family-frame/1.0"}
LIMIT = 40 * 1024 * 1024


class FetchError(Exception):
    """Safe to log and to show: holds no address, key or response body."""


def fetch(url, method="GET", ok=(200,), limit=LIMIT, wait=(10, 30), **kw):
    headers = {**HEADERS, **kw.pop("headers", {})}
    try:
        with requests.request(method, url, headers=headers, timeout=wait, stream=True, **kw) as r:
            if r.status_code not in ok:
                raise FetchError(f"the service answered with error {r.status_code}")
            body, start = bytearray(), time.monotonic()
            for chunk in r.iter_content(65536):
                body += chunk
                if len(body) > limit:
                    raise FetchError("the answer was too large")
                if time.monotonic() - start > 120:
                    raise FetchError("the download took too long")
            return bytes(body), r
    except requests.exceptions.Timeout:
        raise FetchError("the service took too long to answer") from None
    except requests.exceptions.SSLError:
        raise FetchError("a secure connection could not be made") from None
    except requests.exceptions.ConnectionError:
        raise FetchError("no connection") from None
    except (requests.exceptions.RequestException, ValueError):
        raise FetchError("the request failed; check the link or key in .env") from None


def save(path: Path, data: bytes, mode=0o600):
    """Write a whole file or nothing, so a power cut never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, path)


def load_json(path: Path, default=None):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default
