"""Read public catalogue pages used to draw the evaluation sample."""

import gzip
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree


def fetch(url, *, params=None, payload=None, agent="thesis-evaluation/1.0", accept="*/*"):
    if params:
        url += "?" + urlencode(params)
    headers = {"User-Agent": agent, "Accept": accept, "Accept-Encoding": "gzip"}
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    request = Request(url, data=body, headers=headers)
    for attempt in range(5):
        try:
            with urlopen(request, timeout=240) as response:
                raw = response.read()
            return gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw
        except (TimeoutError, URLError) as error:
            if isinstance(error, HTTPError) and error.code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 4:
                raise
            delay = ""
            if isinstance(error, HTTPError):
                delay = error.headers.get("Retry-After", "")
                error.close()
            time.sleep(max(2 ** (attempt + 1), int(delay) if delay.isdigit() else 0))


def get_json(url, **options):
    return json.loads(fetch(url, accept="application/json", **options))


def sitemap_locations(url):
    root = ElementTree.fromstring(fetch(url))
    return [element.text for element in root.iterfind(".//{*}loc")]
