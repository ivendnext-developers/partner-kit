"""S92 — *Loyalty wallet card*: the pure core (no framework, no network), shared by the service and its tests.

A card's **number** is the app's own: ``WC`` and 16 characters drawn at random. It is the only thing about a member that
is on a card or leaves the retailer's site: never their name, code, e-mail address, phone, points or level. The number is
what the till scans; a new one replaces the earlier card, and a number is never used twice.

A member's **link** is the public page's address with ``#s=<the retailer's site>&t=<number>.<runs out>.<signature>`` after
it, signed with the secret the install made for this app's button (the way of samples/s49_post_sale_feedback). What stands
after ``#`` is never sent to a server in an address.

``fix_of`` turns what the site holds into the one sentence *What to fix* shows, or ``""``. ``apple_of`` and ``google_of``
read the retailer's own wallet details. Names of record types and fields follow ``use_prefix``.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import re
import secrets
import time
import urllib.parse

import signing

PREFIX, SETTINGS, NUMBER, LINK = "PP WLC", "PP WLC Settings", "pp_wlc_number", "pp_wlc_link"
MEMBER, EMAIL = "custom_loyalty_member", "custom_email"          # iVendNext Loyalty's tick; the customer's Email field
CONTROL = "IN - Smart Input Control"                             # the scan rows the till reads
START, LETTERS = "WC", "ABCDEFGHJKMNPQRSTUVWXYZ23456789"         # no 0, O, 1, I or L: a cashier may have to type it
LENGTH, LINK_DAYS = 18, 30
SKEW_S = 300                 # a press stamped further than this from our clock is refused (a replay window)
SIG_LEN = 22                 # 22 base64url characters: 132 bits of the HMAC
WARN_DAYS = 30               # an Apple certificate that runs out within these days is told to the retailer
SHAPE = re.compile(rf"{START}[{LETTERS}]{{{LENGTH - len(START)}}}")


def use_prefix(prefix: str) -> None:
    """The app's names under another prefix: *IVENDNEXT WLC Settings*, ``ivendnext_wlc_number`` for the library's app."""
    global PREFIX, SETTINGS, NUMBER, LINK
    field = prefix.lower().replace(" ", "_")
    PREFIX, SETTINGS, NUMBER, LINK = prefix, f"{prefix} Settings", f"{field}_number", f"{field}_link"


# ---- the number and the link ---------------------------------------------------------------------------------------

def new_number() -> str:
    return START + "".join(secrets.choice(LETTERS) for _ in range(LENGTH - len(START)))


def sign(secret: bytes, site: str, number: str, until: int) -> str:
    mac = hmac.new(secret, f"wlc1|{site}|{number}|{until}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode()[:SIG_LEN]


def link_of(page: str, site: str, number: str, secret: bytes, now: float) -> str:
    until = int(now) + LINK_DAYS * 86400
    token = f"{number}.{until}.{sign(secret, site, number, until)}"
    return f"{page.rstrip('/')}/#s={urllib.parse.quote(site, safe='')}&t={token}"


def number_of(site: str, token, secrets_: list[bytes], now: float) -> str | None:
    """The number a link carries, when its signature is the retailer's (the current secret or the one before) and it has
    not run out: else None, and nothing is read."""
    parts = token.split(".") if isinstance(token, str) and len(token) <= 80 else []
    if len(parts) != 3 or not SHAPE.fullmatch(parts[0]) or not re.fullmatch(r"[0-9]{1,12}", parts[1]):
        return None
    number, until, sig = parts[0], int(parts[1]), parts[2].encode()
    if not any(hmac.compare_digest(sign(s, site, number, until).encode(), sig) for s in secrets_):
        return None
    return number if now <= until else None


# ---- the press -----------------------------------------------------------------------------------------------------

def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the press is the retailer's, else why not (samples/s49_post_sale_feedback ``feedback.verify``)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit() and len(ts) <= 12) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    return "" if hmac.compare_digest(want, sig.encode()) else "the signature does not match"


def customer_of_press(body) -> str:
    """The pressed customer's record name, or ``ValueError``."""
    ctx = body.get("context") if isinstance(body, dict) and body.get("point") == "desk_action/1" else None
    records = ctx.get("records") if isinstance(ctx, dict) and ctx.get("v") == 1 else None
    if not isinstance(records, list) or len(records) != 1 or not isinstance(records[0], dict):
        raise ValueError("one customer a press")
    name = records[0].get("name")
    if records[0].get("doctype") != "Customer" or not isinstance(name, str) or not name:
        raise ValueError("not a customer")
    return name


def message(body: str, level: str = "success") -> dict:
    """The answer in the extension point's closed vocabulary (title at most 60, body at most 280)."""
    return {"message": {"title": "Phone wallet card", "body": body if len(body) <= 280 else body[:279] + "…", "level": level},
            "refresh": True}


# ---- the retailer's wallet details ---------------------------------------------------------------------------------

def text(settings: dict, field: str) -> str:
    v = settings.get(field)
    return v.strip() if isinstance(v, str) else ""


def started(settings: dict) -> bool:
    """Whether anybody has entered anything yet: until then the service leaves the site, and this form, alone."""
    return any(text(settings, f) for f in ("card_name", "logo", "apple_pass_type_id", "apple_team_id", "apple_certificate",
                                           "apple_key", "google_issuer_id", "google_key")) or on(settings.get("send_cards"))


def on(v) -> bool:
    return str(v) == "1" or v is True


class Apple:
    def __init__(self, pass_type_id, team_id, key, chain, until):
        self.pass_type_id, self.team_id, self.key, self.chain, self.until = pass_type_id, team_id, key, chain, until


class Google:
    def __init__(self, issuer, email, key):
        self.issuer, self.email, self.key = issuer, email, key


def _missing(settings: dict, wallet: str, fields: dict) -> str:
    gaps = [label for f, label in fields.items() if not text(settings, f)]
    return f"{wallet}: fill in {' and '.join([', '.join(gaps[:-1]), gaps[-1]] if len(gaps) > 1 else gaps)}." if gaps else ""


def apple_of(settings: dict) -> tuple[Apple | None, str]:
    """(the Apple details ready to sign with, the sentence that says what to put right). Neither when none is entered."""
    fields = {"apple_pass_type_id": "Pass type ID", "apple_team_id": "Team ID", "apple_certificate": "Certificate",
              "apple_key": "Certificate key"}
    if not any(text(settings, f) for f in fields):
        return None, ""
    gap = _missing(settings, "Apple Wallet", fields)
    if gap:
        return None, gap
    try:
        certs = signing.certificates(settings["apple_certificate"])
    except ValueError:
        certs = []
    if not certs:
        return None, ("Apple Wallet: Certificate cannot be read. Paste its whole text, from BEGIN CERTIFICATE to END "
                      "CERTIFICATE.")
    try:
        key = signing.private_key(settings["apple_key"])
    except ValueError as e:
        return None, ("Apple Wallet: Certificate key has a password. Paste a copy without one, as the guide shows."
                      if str(e) == "password" else
                      "Apple Wallet: Certificate key cannot be read. Paste its whole text, from BEGIN to END PRIVATE KEY.")
    own = next((c for c in certs if c.modulus == key.n), None)            # in whichever order they were pasted
    if own is None:
        return None, "Apple Wallet: Certificate and Certificate key do not belong together. Paste the pair you made together."
    above = next((c for c in certs if c.subject == own.issuer and c is not own), None)
    if above is None:
        return None, ("Apple Wallet: paste Apple's own certificate (Worldwide Developer Relations) under yours in "
                      "Certificate.")
    for name, field, label in (("UID", "apple_pass_type_id", "Pass type ID"), ("OU", "apple_team_id", "Team ID")):
        if own.names.get(name) and own.names[name] != text(settings, field):
            return None, f"Apple Wallet: Certificate was made for the {label} {own.names[name][:80]}. Enter that one."
    return Apple(text(settings, "apple_pass_type_id"), text(settings, "apple_team_id"), key, [own, above], own.until), ""


def google_of(settings: dict) -> tuple[Google | None, str]:
    fields = {"google_issuer_id": "Issuer ID", "google_key": "Service account key"}
    if not any(text(settings, f) for f in fields):
        return None, ""
    gap = _missing(settings, "Google Wallet", fields)
    if gap:
        return None, gap
    if not re.fullmatch(r"[0-9]{5,30}", text(settings, "google_issuer_id")):
        return None, "Google Wallet: Issuer ID is a number. Copy it from your Google Wallet issuer account."
    try:
        d = json.loads(settings["google_key"])
        email, key = d["client_email"], signing.private_key(d["private_key"])
        if not isinstance(email, str) or not email:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return None, "Google Wallet: Service account key cannot be read. Paste the whole JSON file."
    return Google(text(settings, "google_issuer_id"), email, key), ""


class SetUp:
    """What the settings record alone says: the name, the logo, the wallets ready to use and the first thing to fix."""

    def __init__(self, settings: dict, now: float):
        self.name, self.logo = text(settings, "card_name"), text(settings, "logo")
        self.apple, apple_fix = apple_of(settings)
        self.google, google_fix = google_of(settings)
        today = datetime.datetime.fromtimestamp(now, datetime.timezone.utc)
        self.apple_until = self.apple.until.date().isoformat() if self.apple else ""
        run_out = self.apple is not None and self.apple.until <= today
        self.warning = ""
        if self.apple and not run_out and self.apple.until <= today + datetime.timedelta(days=WARN_DAYS):
            self.warning = (f"The Apple certificate runs out on {self.apple_until}. Make a new one in your Apple developer "
                            "account and paste it in Certificate before then.")
        if not self.name:
            self.fix = "Fill in Name on the card."
        elif apple_fix or google_fix:
            self.fix = apple_fix or google_fix
        elif not (self.apple or self.google):
            self.fix = "Fill in the details of Apple Wallet or of Google Wallet: the guide shows where each one comes from."
        elif run_out:
            self.fix = f"The Apple certificate ran out on {self.apple_until}. Make a new one and paste it in Certificate."
        else:
            self.fix = logo_fix(self.logo, self.google is not None)
        if run_out:
            self.apple = None                  # an iPhone refuses a card signed with it: the page offers Google alone


def logo_fix(logo: str, needed: bool) -> str:
    if not logo:
        return "Attach your Logo: Google Wallet shows no card without one." if needed else ""
    if logo.startswith("/private/"):
        return "Untick Private on the Logo's file, so that Apple and Google can show it."
    if not (logo.startswith("/files/") and logo.lower().endswith(".png")):
        return "Attach the Logo as a PNG picture."
    return ""


# ---- the site's own set-up -----------------------------------------------------------------------------------------

def scan_row(control: dict) -> tuple[bool, bool]:
    """(whether the scan control has this app's row, whether it is switched on)."""
    rows = [r for r in control.get("search_sequence") or [] if r.get("search_criteria") == "Customer" and r.get("search_field") == NUMBER]
    return bool(rows), any(on(r.get("enable_scan")) for r in rows)


def with_row(control: dict) -> list:
    """The control's rows as read, each whole and with its own name, and this app's after them."""
    return [*(control.get("search_sequence") or []),
            {"search_criteria": "Customer", "search_field": NUMBER, "enable": 0, "enable_scan": 1, "display_line_no": "1"}]


def condition() -> str:
    """The condition the guide gives for the member's mail: safe on every save of a customer, even with the field gone."""
    return f'doc.get("{LINK}")'


def mail_fix(notes: list) -> str:
    """What is wrong with the notification that mails a member their link: ``notes`` are the notifications on Customer
    that watch the link field, one row a recipient."""
    if not notes:
        return "Make the e-mail your members get: a new Notification on Customer, as the guide's section The card e-mail shows."
    by_name: dict = {}
    for r in notes:
        n = by_name.setdefault(r.get("name"), dict(r, to=set()))
        n["to"].add(r.get("receiver_by_document_field"))
    live = [n for n in by_name.values() if on(n.get("enabled"))]
    if not live:
        return f"The Notification {next(iter(by_name))} is switched off: open it and tick Enabled."
    for n in live:
        said = "".join(str(n.get("condition") or "").split()).replace("'", '"')
        if said != condition() or n.get("condition_type") not in (None, "", "Python"):
            return f"In the Notification {n['name']}, paste the Condition from the guide: {condition()}"
        if n.get("event") != "Value Change" or n.get("channel") != "Email" or EMAIL not in n["to"]:
            return (f"In the Notification {n['name']}, set Channel to Email, Send Alert On to Value Change and Receiver By "
                    "Document Field to custom_email (Email).")
    if len(live) > 1:
        return f"Two Notifications send the card e-mail ({live[0]['name']} and {live[1]['name']}): switch one off."
    return ""


def site_fix(retail: dict, masks: list, control: dict, notes: list) -> str:
    """The first thing on the site itself that would leave a member with a card that does not scan, or with no mail."""
    if not on(retail.get("allow_customer_scanning")):
        return "In the Retail Setting, tick Allow Customer Scanning: without it no till reads a member's card."
    for m in masks:
        s = str(m.get("start_sentinel") or "").strip().upper()
        if s and (START.startswith(s) or s.startswith(START)):
            return (f"The Barcode Mask {m.get('name')} starts with {s}, as the card numbers do, so the till would read a card "
                    "as a scale label. Change its start.")
    there, live = scan_row(control)
    if there and not live:
        return (f"In the Input Control {CONTROL}, tick Enable Search On Scan on the row Phone wallet card number: it was "
                "switched off, so no till reads a card.")
    return mail_fix(notes)


# ---- consent -------------------------------------------------------------------------------------------------------

def agreed(purpose: list, consents: list) -> set | None:
    """The customers who said yes, by their newest consent (``consents`` newest first); None for everyone (a purpose that
    needs no consent). A purpose the Consent app does not list is nobody (kit recipe *Consent*, *Asking before you send*)."""
    if not purpose:
        return set()
    if on(purpose[0].get("needs_no_consent")):
        return None
    newest: dict = {}
    for c in consents:
        newest.setdefault(c.get("customer"), c.get("status"))
    return {c for c, status in newest.items() if c and status == "Given"}


# ---- where sending stands ------------------------------------------------------------------------------------------

class Mark:
    """Where sending stands, kept in the settings record's hidden field.

    A round goes through the members who wait, newest first, and the next one starts on the day after it ended: ``down`` is the ``modified`` of the last one read,
    ``refused`` how many the site would not save, ``names`` who (with the ``modified`` they had: a record saved since is
    tried again at once), ``said`` what was last said of them. A refused member keeps their place in the list, so without
    this a few hundred of them would stand before everyone else for good.

    ``top`` is the newest change the last pass saw: a member changed after it waits one pass, because somebody may still have
    that record open at a till, and a save under their hands makes the till load it again without what they typed.

    ``mail`` is the card e-mail (the Notification and when it was last changed) a first opened card has proved, and
    ``since`` when another one took its place: a site mails nothing when a message has a fault in it, and says so in its
    Error Log only, so a changed e-mail is proved again before anybody else is sent one."""

    KEPT = 200                   # refused customers remembered by name

    def __init__(self, stored, day: str):
        try:
            d = json.loads(stored) if stored else {}
        except (ValueError, TypeError):
            d = {}
        d = d if isinstance(d, dict) else {}
        self.said, self.top, self.mail, self.since = (str(d.get(k) or "") for k in ("said", "top", "mail", "since"))
        d = d if d.get("day") == day or not d.get("done") else {}      # a round longer than a day goes on where it was
        names = d.get("names")
        self.day, self.down, self.done = day, str(d.get("down") or ""), bool(d.get("done"))
        self.refused, self.names = int(d.get("refused") or 0), dict(names) if isinstance(names, dict) else {}

    def refuse(self, name: str, modified: str) -> None:
        if name not in self.names:
            self.refused += 1
        kept = {**self.names, name: str(modified)}
        while len(kept) > self.KEPT:                     # the newest stay: they are the ones each pass looks at again
            del kept[min(kept, key=kept.get)]
        self.names = kept

    def saved(self, name: str) -> None:
        if self.names.pop(name, None) is not None:
            self.refused -= 1

    def tried(self, member: dict) -> bool:
        return self.names.get(member["name"]) == str(member.get("modified"))

    def another_mail(self, notes: list, now: float) -> bool:
        """Whether the card e-mail is another than the one last seen, which is then the one to prove."""
        mail = next((f"{n.get('name')}|{n.get('modified')}" for n in notes if on(n.get("enabled"))), "")
        if not mail or mail == self.mail:
            return False
        before, self.mail = self.mail, mail
        if before:
            self.since = str(int(now))
        return bool(before)

    def stands(self, notes: list) -> bool:
        """Whether the card e-mail is still, whole and unchanged, the one this pass began with."""
        return not mail_fix(notes) and any(f"{n.get('name')}|{n.get('modified')}" == self.mail for n in notes)

    def proves(self, token: str) -> bool:
        """Whether an opened link was made since the card e-mail last changed."""
        made = int(token.split(".")[1]) - LINK_DAYS * 86400
        return made >= int(self.since or 0)

    def stored(self) -> str:
        return json.dumps({k: getattr(self, k) for k in ("day", "down", "done", "refused", "names", "said", "top", "mail", "since")},
                          ensure_ascii=False, sort_keys=True)


def refused_words(mark: Mark) -> str:
    n, latest = mark.refused, next(reversed(mark.names), "")
    if n < 1 or not latest:
        return ""
    if n == 1:
        return f"Customer {latest} could not be saved. Open it in Desk, change any field and press Save: Desk says why."
    return f"{n} customers could not be saved, {latest} among them. Open it in Desk, change any field and press Save: Desk says why."
