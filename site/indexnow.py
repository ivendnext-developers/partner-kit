#!/usr/bin/env python3
"""Tell Bing and the other IndexNow engines which pages of developer.ivendnext.com changed in a deploy.

    python3 site/indexnow.py OLD_SITEMAP.xml          after the deploy: compares with the live sitemap and sends the changes

OLD_SITEMAP.xml is the live sitemap saved just before the deploy (an empty or missing file sends nothing: a first
deploy is found through the sitemap anyway). A page is sent when it is new or its lastmod moved. The key file
(KEY.txt at the site's root) is written by build.py. It never fails the deploy: a refusal is printed and the run goes on.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

DOMAIN = "developer.ivendnext.com"
KEY = "5b0d7f3c9e2a4c18a6f1d2e7b9c4a0f3"   # public by design: IndexNow checks it at https://DOMAIN/KEY.txt
ENDPOINT = "https://api.indexnow.org/indexnow"


def entries(xml: str) -> dict[str, str]:
    """{address: lastmod} from a sitemap."""
    return {loc: mod for loc, mod in re.findall(r"<loc>([^<]+)</loc>(?:<lastmod>([^<]*)</lastmod>)?", xml)}


def changed(old: dict[str, str], new: dict[str, str]) -> list[str]:
    return sorted(u for u, mod in new.items() if old and old.get(u) != mod)


def send(urls: list[str]) -> str:
    body = json.dumps({"host": DOMAIN, "key": KEY, "keyLocation": f"https://{DOMAIN}/{KEY}.txt",
                       "urlList": urls[:10000]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return f"IndexNow: {len(urls)} pages sent, HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return f"IndexNow refused {len(urls)} pages: HTTP {e.code} {e.read()[:200]!r}"
    except OSError as e:
        return f"IndexNow not reached: {e}"


def main() -> int:
    old_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    old = entries(old_path.read_text("utf-8")) if old_path and old_path.exists() else {}
    if not old:
        print("IndexNow: no sitemap from before the deploy; nothing sent")
        return 0
    try:
        with urllib.request.urlopen(f"https://{DOMAIN}/sitemap.xml", timeout=60) as r:
            new = entries(r.read().decode("utf-8"))
    except Exception as e:  # never fail the deploy
        print(f"IndexNow: the live sitemap did not load ({e}); nothing sent")
        return 0
    urls = changed(old, new)
    print(send(urls) if urls else "IndexNow: no page changed; nothing sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
