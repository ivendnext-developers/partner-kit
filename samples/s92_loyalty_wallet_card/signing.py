"""S92 — *Loyalty wallet card*: the two signatures a wallet card needs, with the standard library only.

    key = private_key(text)            a PEM private key (PKCS #8 or PKCS #1, RSA, no password), or ``ValueError``
    chain = certificates(text)         the PEM certificates in the text, in order, each read (``Certificate``)
    sign(key, message)                 RSASSA-PKCS1-v1_5 with SHA-256 (RFC 8017): what a Google JWT (RS256) carries
    detached(key, chain, data, when)   a detached PKCS #7 / CMS signature (RFC 5652) with the signing time and the chain:
                                       the ``signature`` file of an Apple pass

A hosted function has no crypto package, and these two uses need one operation: RSA with a key the retailer pasted. The
signing blinds the message (a fresh random factor each time) and checks its own result before it is given out, so a fault
in the arithmetic never leaves the service. Nothing here reads or checks anyone else's signature.
"""

from __future__ import annotations

import base64
import binascii
import datetime
import hashlib
import math
import re
import secrets

RSA_OID, SHA256_OID = "1.2.840.113549.1.1.1", "2.16.840.1.101.3.4.2.1"
DATA_OID, SIGNED_OID = "1.2.840.113549.1.7.1", "1.2.840.113549.1.7.2"
TYPE_OID, DIGEST_OID, TIME_OID = "1.2.840.113549.1.9.3", "1.2.840.113549.1.9.4", "1.2.840.113549.1.9.5"
NAMES = {"0.9.2342.19200300.100.1.1": "UID", "2.5.4.3": "CN", "2.5.4.11": "OU"}      # Apple's pass type ID and team ID
SHA256_INFO = bytes.fromhex("3031300d060960864801650304020105000420")      # RFC 8017, section 9.2, note 1
PEM = re.compile(r"-----BEGIN ([A-Z0-9 ]+)-----(.*?)-----END \1-----", re.S)


# ---- DER: just what a key, a certificate and a signature need -------------------------------------------------------

def _read(der: bytes, at: int = 0) -> tuple[int, bytes, int, int]:
    """(tag, content, where the element starts, where the next one starts)."""
    try:
        tag, n, i = der[at], der[at + 1], at + 2
        if n & 0x80:
            more = n & 0x7F
            if not 1 <= more <= 4:
                raise ValueError("not DER")
            n, i = int.from_bytes(der[i:i + more], "big"), i + more
    except IndexError:
        raise ValueError("not DER") from None
    if i + n > len(der):
        raise ValueError("not DER")
    return tag, der[i:i + n], at, i + n


def _parts(der: bytes) -> list[tuple[int, bytes, bytes]]:
    """Each element of a SEQUENCE's or SET's content: (tag, content, the whole element)."""
    out, at = [], 0
    while at < len(der):
        tag, body, start, end = _read(der, at)
        out.append((tag, body, der[start:end]))
        at = end
    return out


def _size(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag: int, *content: bytes) -> bytes:
    body = b"".join(content)
    return bytes([tag]) + _size(len(body)) + body


def _seq(*c: bytes) -> bytes:
    return _tlv(0x30, *c)


def _set(*c: bytes) -> bytes:
    return _tlv(0x31, *sorted(c))          # DER orders a SET OF by its elements' bytes


def _int(n: int) -> bytes:
    return _tlv(0x02, n.to_bytes(n.bit_length() // 8 + 1, "big"))


def _oid(text: str) -> bytes:
    a, b, *rest = (int(x) for x in text.split("."))
    out = bytearray()
    for n in (a * 40 + b, *rest):
        part = [n & 0x7F]
        while n := n >> 7:
            part.append(0x80 | n & 0x7F)
        out += bytes(reversed(part))
    return _tlv(0x06, bytes(out))


def _oid_text(body: bytes) -> str:
    nums, n = [], 0
    for b in body:
        n = n << 7 | b & 0x7F
        if not b & 0x80:
            nums.append(n)
            n = 0
    if not nums:
        return ""
    first = min(nums[0] // 40, 2)
    return ".".join(str(x) for x in (first, nums[0] - 40 * first, *nums[1:]))


# ---- keys and certificates -----------------------------------------------------------------------------------------

class Key:
    def __init__(self, n: int, e: int, d: int, p: int, q: int):
        self.n, self.e, self.d, self.p, self.q = n, e, d, p, q
        self.size = (n.bit_length() + 7) // 8


class Certificate:
    """What this app reads of a certificate: its whole DER, its serial number and issuer (they name it in a signature),
    its subject's names, its key's modulus and its last day."""

    def __init__(self, der: bytes):
        self.der = der
        outer = _parts(_read(der)[1])
        fields = _parts(outer[0][1])
        if fields and fields[0][0] == 0xA0:                    # [0] version
            fields = fields[1:]
        if len(fields) < 6:
            raise ValueError("not a certificate")
        self.serial, self.issuer, self.subject = int.from_bytes(fields[0][1], "big"), fields[2][2], fields[4][2]
        self.until = _time(*_parts(fields[3][1])[1][:2])
        self.names: dict = {}
        for _t, rdn, _w in _parts(fields[4][1]):
            for _t2, pair, _w2 in _parts(rdn):
                oid, value = _parts(pair)[:2]
                name = NAMES.get(_oid_text(oid[1]))
                if name:
                    self.names.setdefault(name, value[1].decode("utf-8", "replace"))
        bits = _parts(fields[5][1])
        self.modulus = 0
        if _oid_text(_parts(bits[0][1])[0][1]) == RSA_OID:
            self.modulus = int.from_bytes(_parts(_read(bits[1][1][1:])[1])[0][1], "big")


def _time(tag: int, body: bytes) -> datetime.datetime:
    text = body.decode("ascii", "replace")
    if tag == 0x17:                                            # UTCTime: two digits of a year, 1950 to 2049
        text = ("19" if text[:2] >= "50" else "20") + text
    return datetime.datetime.strptime(text[:14], "%Y%m%d%H%M%S").replace(tzinfo=datetime.timezone.utc)


def _blocks(text) -> list[tuple[str, bytes]]:
    out = []
    for name, body in PEM.findall(text if isinstance(text, str) else ""):
        try:
            out.append((name, base64.b64decode("".join(body.split()), validate=True)))
        except (binascii.Error, ValueError):
            raise ValueError("not PEM") from None
    return out


def private_key(text) -> Key:
    """The first private key in the text. ``ValueError("password")`` when it is locked with one."""
    if isinstance(text, str) and ("ENCRYPTED PRIVATE KEY" in text or "4,ENCRYPTED" in text):
        raise ValueError("password")
    for name, der in _blocks(text):
        try:
            if name == "PRIVATE KEY":                          # PKCS #8: version, algorithm, the key's own DER
                _v, algorithm, inner = _parts(_read(der)[1])[:3]
                if _oid_text(_parts(algorithm[1])[0][1]) != RSA_OID:
                    raise ValueError("not RSA")
                der = inner[1]
            elif name != "RSA PRIVATE KEY":
                continue
            nums = [int.from_bytes(b, "big") for t, b, _w in _parts(_read(der)[1]) if t == 0x02]
            key = Key(*nums[1:6])
        except (IndexError, TypeError):
            raise ValueError("not a key") from None
        if key.p * key.q != key.n or key.size < 256:           # both wallets ask for 2,048 bits
            raise ValueError("not a key")
        return key
    raise ValueError("no key")


def certificates(text) -> list[Certificate]:
    try:
        return [Certificate(der) for name, der in _blocks(text) if name == "CERTIFICATE"]
    except (IndexError, ValueError):
        raise ValueError("not a certificate") from None


# ---- signing -------------------------------------------------------------------------------------------------------

def sign(key: Key, message: bytes) -> bytes:
    digest = SHA256_INFO + hashlib.sha256(message).digest()
    m = int.from_bytes(b"\x00\x01" + b"\xff" * (key.size - len(digest) - 3) + b"\x00" + digest, "big")
    while True:                                                # a factor of our own hides the message from the clock
        r = secrets.randbelow(key.n - 2) + 2
        if math.gcd(r, key.n) == 1:
            break
    c = m * pow(r, key.e, key.n) % key.n
    sp, sq = pow(c % key.p, key.d % (key.p - 1), key.p), pow(c % key.q, key.d % (key.q - 1), key.q)
    s = (sq + key.q * ((sp - sq) * pow(key.q, -1, key.p) % key.p)) * pow(r, -1, key.n) % key.n
    if pow(s, key.e, key.n) != m:                              # a wrong half would give the key away: never given out
        raise ValueError("the signature did not check")
    return s.to_bytes(key.size, "big")


def detached(key: Key, chain: list[Certificate], data: bytes, when: datetime.datetime) -> bytes:
    """SignedData over ``data`` (not carried), signed by ``chain[0]``'s key, with every certificate of the chain."""
    sha256 = _seq(_oid(SHA256_OID), _tlv(0x05))
    stamp = when.astimezone(datetime.timezone.utc).strftime("%y%m%d%H%M%SZ").encode()
    signed = _set(_seq(_oid(TYPE_OID), _set(_oid(DATA_OID))), _seq(_oid(TIME_OID), _set(_tlv(0x17, stamp))),
                  _seq(_oid(DIGEST_OID), _set(_tlv(0x04, hashlib.sha256(data).digest()))))
    signer = _seq(_int(1), _seq(chain[0].issuer, _int(chain[0].serial)), sha256,
                  _tlv(0xA0, _read(signed)[1]),                # signed as a SET, carried as [0] with the same content
                  _seq(_oid(RSA_OID), _tlv(0x05)), _tlv(0x04, sign(key, signed)))
    body = _seq(_int(1), _set(sha256), _seq(_oid(DATA_OID)), _tlv(0xA0, *sorted(c.der for c in chain)), _set(signer))
    return _seq(_oid(SIGNED_OID), _tlv(0xA0, body))
