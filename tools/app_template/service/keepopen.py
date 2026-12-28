"""A site's address that keeps its connections open while one call of the till is answered (standard library only).

A new connection costs two or three round trips before its first read. A check that reads a site in six rounds pays that six times: from another
continent it is most of the seconds the till waits. So give each call a ``Site`` of its own in place of the plain address, and send every read of
that call through ``send``:

    shop = {"url": keepopen.Site(record["url"]), "key": ...}
    status, raw = keepopen.send(shop["url"], "GET", "/api/resource/Item?...", {"Authorization": f"token {key}"}, timeout=1.0)

``Site`` is a string, the address, so everything that compares or joins the address works as before. Its connections close with it, when the call's
answer is made. A plain string is taken too: one connection, closed after. ``samples/s97_stamp_cards/service/retailer.py`` has its own, which
opens some more beside the first read.
"""
from __future__ import annotations

import http.client
import ssl
import time
import urllib.parse

TLS = ssl.create_default_context()      # made once: it reads every certificate authority, which a small function would do again for each connection
ERRORS = (OSError, ValueError, http.client.HTTPException)       # what ``send`` may raise: OSError holds timeouts, TLS and a cut connection


class Site(str):
    """One call's address of the site, and the connections it has open and idle."""

    def __new__(cls, url: str):
        site = super().__new__(cls, url.rstrip("/"))
        at = urllib.parse.urlsplit(site)
        site.host, site.path, site.tls = at.netloc, at.path, at.scheme == "https"
        site.keep, site.idle = True, []         # append and pop are safe between the threads that read side by side
        return site

    def new(self, timeout: float) -> http.client.HTTPConnection:
        if self.tls:
            return http.client.HTTPSConnection(self.host, timeout=timeout, context=TLS)
        return http.client.HTTPConnection(self.host, timeout=timeout)

    def __del__(self):
        for line in self.idle:
            line.close()


def send(url: str, method: str, path: str, headers: dict, body: bytes | None = None, timeout: float = 1.0, again: bool = True) -> tuple[int, bytes]:
    """``(status, the answer's bytes)`` of one call to the site, whatever its status; one of ``ERRORS`` when there was none. No redirect is followed: a
    key never travels to another host. When the site has closed a kept connection meanwhile, the call is made once more on a new one, in the time that
    is left: ``again=False`` for a call that must not be sent twice."""
    site = url if isinstance(url, Site) else Site(url)
    end = time.monotonic() + timeout
    try:
        line = kept = site.idle.pop()
        line.sock.settimeout(timeout)
    except IndexError:
        line, kept = site.new(timeout), None
    while True:
        try:
            line.request(method, site.path + path, body, {"User-Agent": "ivendnext-app", **headers})    # some firewalls refuse a call that names none
            r = line.getresponse()
            raw = r.read()
            break
        except ERRORS:
            line.close()
            left = end - time.monotonic()
            if kept:                    # a site that closes without a word may close every one: this call keeps no more of them
                site.keep, site.idle = False, []
            if not kept or not again or left <= 0:      # a site that was too slow has no time left
                raise
            line, kept = site.new(left), None
    if r.will_close or site is not url or not site.keep:
        line.close()
    else:
        site.idle.append(line)
    return r.status, raw
