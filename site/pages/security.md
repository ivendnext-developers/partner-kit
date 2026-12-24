# Security and the handshake

This page shows how a retailer and your app trust each other, from the retailer's consent at install to the goodbye call at uninstall. Every step below is what iVendNext and the kit's template do today. Where a step does not reach yet, the page says so.

![The path from a retailer's consent to your app's answer: consent, your app's user, the connect, a signed press, your app's check, the answer, API calls as your app's user, and the goodbye](security_path.svg)

## The path, step by step

1. **The retailer consents at install.** Before anything installs, the retailer's administrator reads *What it will do* and ticks the box. iVendNext writes that text from your app itself. The site refuses an install whose consent does not match what the install would add, and a new version asks again. The install adds any role that your manifest names and the site lacks. It also makes a separate secret for each till key.
2. **Your app gets a user.** An app with an event feed (the queue of changes that your app reads from the retailer's iVendNext) gets a separate user from its install, with one narrow role. For a hosted app, the site makes that user's key at the first connect. An app with no feed gets one integration user, with one narrow role. The retailer's administrator makes (or chooses) that user and makes its key. For a fiscal reader your manifest declares, the install makes the user, without a key. Your service reads and writes only through the API, as that user, and sees only what the role allows. It never connects to the retailer's database. ([The event feed recipe](../../recipes/event_feed.md) and the [integration user recipe](../../recipes/integration_user.md).)
3. **The site connects to your app.** A retailer installs a hosted app from the App library, from its public list or the *Made for you* shelf. The retailer's site then sends your app four things:
   - its App library key;
   - its address;
   - the secrets the install made;
   - your app's user's key (for an app with an event feed, the user the install made; for one without, once the administrator has made it).

   Your app checks that iVendNext signed the key, for your app and for that site, and then keeps the retailer's secrets. This call is not signed: the key is its credential.
4. **Every press is signed.** When a cashier presses your till key, the retailer's site signs the call with that key's secret and, to an app hosted with us, names itself in a header.
5. **Your app checks the signature first.** It checks the signature before it reads the call. It refuses each of these with `401`: a call more than five minutes old, a call signed with another retailer's secret, and a retailer it does not know. The template does all of this (below).
6. **Your app answers within the time.** A till key has 3 seconds unless raised: up to 5 from your manifest, 10 at most on the record the retailer's System Manager keeps.
7. **Your app calls iVendNext back** at the retailer's address, never at an address a call names, with its user's key.
8. **At uninstall**, the site sends the goodbye call to a hosted app it connected, from the public list or a *Made for you* shelf, and your app forgets the retailer and its secrets. The site does not tell a shelf app that it could not connect (the app has no key for that site), so disconnect that retailer yourself. Before it removes anything, the site saves your app's records to a private file of the retailer's. It then removes the records, fields, roles and keys that the install added.

**Where the connect does not reach.** The site connects automatically only to an app that is hosted at an `*.ivendnext.app` address and installed from the App library. That means its public list, or a customer's *Made for you* shelf. Each time you publish the app to a customer's shelf, the shelf carries your app's key for that customer's sites. You connect an app on your server manually: put the retailer's secret in your app's settings, and run the template for that one retailer.

## The check, as the template does it

Your app checks every call against the raw body before anything reads it. This is the template's function, from `tools/app_template/service/app.py`, unchanged:

```python
def verified(secrets: list, headers, raw: bytes) -> bool:
    ts, sig = headers.get("X-iVendNext-Timestamp") or "", headers.get("X-iVendNext-Signature") or ""
    if not (ts.isascii() and ts.isdigit() and len(ts) <= 12) or abs(time.time() - int(ts)) > SKEW_S:   # "²" is a digit int() refuses; a long string is never parsed
        return False
    for secret in secrets:
        want = base64.b64encode(hmac.new(secret, ts.encode() + b"." + raw, hashlib.sha256).digest())
        if hmac.compare_digest(want, sig.encode()):
            return True
    return False
```

- **`secrets`** is the one retailer's secret, or, when your app serves many retailers, the secret of the retailer the call names in `X-iVendNext-Site`. A retailer your app does not know has no secret, so its call fails.
- **`SKEW_S`** is 300 seconds. Keep your server's clock right.
- **The key check at connect** is `check_key` in `tools/app_template/service/shops.py`: the key's signature, its app and its site.

Write your app on the template and keep this check. A retailer's site checks only that your app is at a public HTTPS address; then it checks the answer, its time and its shape.

## Rotating a secret

- **A retailer's secret for your app.** When the retailer's administrator changes a key's secret and presses *Connect again*, or reinstalls your app, the site sends your app the new secrets. Your app keeps the previous ones until the next connect, so nothing breaks while the retailer moves over. To stop a leaked secret working, the retailer connects twice.
- **One retailer, run manually.** Set the new secret in the retailer's iVendNext, then set the old one as `IVN_POINT_SECRET_PREVIOUS` and the new one as `IVN_POINT_SECRET` in your app. Both are accepted. Remove the old one after a day.
- **Your app's user.** The retailer's administrator presses *Generate Keys* again on the app's user, and iVendNext refuses the old secret at once. For a hosted app, the administrator then presses *Connect again* and the site sends your app the new key.
- **On CitiXsys hosting,** we keep a container's secrets in our secret store, never in a file. Send us the new one when you rotate. A function keeps no secret: each retailer's secrets arrive with that retailer's connect.

## When your app is down

The retailer keeps selling. The cashier reads one of these, and nothing is added to the sale:

- *"⟨key⟩ did not answer in time. Nothing was added to the sale."* (slow)
- *"⟨key⟩ could not finish. Nothing was added to the sale."* (down, an error, or a bad signature). From release 27.1.0, a 401 from an app that CitiXsys hosts reads *"⟨key⟩ is not connected to this site. Ask an administrator to open the app's Details in the App library and press Connect again, then try again."* That is a site your app does not know, or a signature that does not match.

Your reconciliation pull catches up on what happened while you were down. [The till key page](../../contracts/pages/remote_till_key.md) lists every message the cashier can read.

## What a retailer can check

Each app's card in the [App library](https://library.ivendnext.app) says where the app sends data, whether an outside service reads and writes through a separate user, and how many Desk users it needs. The retailer's administrator sees each connected app under *Connected apps*, with *Hosted by CitiXsys* beside an app we host. For the retailer's side of this story, see the library's [trust page](https://library.ivendnext.app/trust) and [how apps run](https://library.ivendnext.app/how-apps-run).

## See also

[Host with CitiXsys or on your server](apps.md) · [API reference](api.md) · [Publish your app](publish.md) · [Reporting a security problem](../../SECURITY.md)
