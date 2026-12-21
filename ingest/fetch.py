import gzip
import time
import urllib.error
import urllib.request

from db import ROOT

RAW = ROOT / "data" / "raw"


def get(url):
    """Fetch a URL, retrying network errors, rate limits and server errors."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if attempt == 4 or not (e.code == 429 or e.code >= 500):
                raise
        except OSError:
            if attempt == 4:
                raise
        time.sleep(2 ** (attempt + 1))


def cached(path, url):
    """Fetch a file once and keep it, compressed, under data/raw."""
    path = RAW / f"{path}.gz"
    if path.exists():
        return gzip.decompress(path.read_bytes())
    body = get(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(body))
    tmp.rename(path)
    return body
