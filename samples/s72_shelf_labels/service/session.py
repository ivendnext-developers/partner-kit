"""S72 — who opened the shelf price check page: the site's signed context, and the page's own session (standard library).

Copied from S80 (``samples/s80_competitor_prices/service/app.py``, kit ``main`` ``f4ee3c35``), which took it from S66: a
defect here is a defect there. The site signs the page's context with that page's own secret; ``open`` checks it and its
expiry, then hands the page a session signed with the same secret and as long as a shift, so a round is never cut off.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json

CONTEXT_SKEW_S = 60
SESSION_S = 12 * 3600                # the page's own session: a shift, so checks kept on the device still go
SESSION_TAG = b"slp-session|"        # what a session's signature covers besides its body: never a context's bytes


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def read_context(ctx, secret: str, now: float) -> tuple[dict | None, str]:
    """``(payload, "")`` for a context the site signed with ``secret`` that has not run out, else ``(None, why)``.
    ⛔ The signature is checked BEFORE the payload is parsed, over the bytes as they came (S17)."""
    if not isinstance(ctx, str) or ctx.count(".") != 1 or len(ctx) > 16384:
        return None, "unknown"
    body, sig = ctx.split(".")
    try:
        raw, got = _unb64(body), _unb64(sig)
    except (binascii.Error, ValueError):
        return None, "unknown"
    if not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).digest(), got):
        return None, "unknown"
    try:
        payload = json.loads(raw)
    except ValueError:
        return None, "unknown"
    if not isinstance(payload, dict) or payload.get("v") != 1 or not isinstance(payload.get("nonce"), str):
        return None, "unknown"
    if not isinstance(payload.get("exp"), int) or now > payload["exp"] or payload.get("iat", 0) > now + CONTEXT_SKEW_S:
        return None, "late"
    return payload, ""


def make_session(secret: str, site: str, user: str, now: float) -> str:
    body = _b64(json.dumps({"s": site, "u": user, "x": int(now) + SESSION_S},
                           separators=(",", ":")).encode())
    return body + "." + _b64(hmac.new(secret.encode(), SESSION_TAG + body.encode(), hashlib.sha256).digest())


def session_claims(token) -> dict | None:
    """What a session says (its site and user), read BEFORE its signature is checked, only to find the secret."""
    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 2048:
        return None
    try:
        claims = json.loads(_unb64(token.split(".")[0]))
    except (binascii.Error, ValueError):
        return None
    ok = isinstance(claims, dict) and all(isinstance(claims.get(k), str) for k in ("s", "u"))
    return claims if ok and isinstance(claims.get("x"), int) else None


def session_holds(token: str, secret: str) -> bool:
    body, _, sig = token.partition(".")
    try:
        got = _unb64(sig)
    except (binascii.Error, ValueError):
        return False
    return hmac.compare_digest(hmac.new(secret.encode(), SESSION_TAG + body.encode(), hashlib.sha256).digest(), got)
