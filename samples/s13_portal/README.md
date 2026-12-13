# S13: A standalone portal with "Sign in with iVendNext"

This sample is a small web app that runs on your server. A person from the retailer opens it and signs in with their iVendNext account. They allow the app, and then see the latest sales that their account may see. A store user sees the sales of their store and of no other store. A person who has no right to see sales gets a plain sentence instead. Each sale links to the same record in the retailer's Desk. The portal keeps the sign-in token on its server, and Sign out ends it.

![A guest opens the portal: one button, no sale](screenshots/01_portal_sign_in.png)

**Industries:** every industry

**When to use it:** you need a screen outside the retailer's iVendNext, for people who already have iVendNext accounts. If the screen can be inside the retailer's iVendNext, use the native screens first (guide chapter 13a).

**Door:** Outside app

## Start from it

**Copy by hand: not an app made here.** Copy `samples/s13_portal/` into your repository. It is one file, `portal.py`, and its pages use the kit's stylesheet.

## What to change

What a partner usually changes:

- **The list:** which records the page shows and which columns (`portal.py`; `LIST_LIMIT` is 20 POS Invoice records).
- **The words:** the sign-in page, and the sentence that a person with no right to see sales gets.
- **The settings:** `PORTAL_SHOP`, `PORTAL_CLIENT_ID`, `PORTAL_CLIENT_SECRET` and `PORTAL_REDIRECT`; optionally `PORTAL_PORT` (8141), `PORTAL_HOST`, `PORTAL_SECURE=1` and `PORTAL_KIT`.
- **The look:** the pages use `ivn-kit.css`; change it there, not in the portal.

More: the [recipe](../../recipes/portal.md).

**The customer sets:** an **OAuth Client** in Desk for the portal. OAuth is the standard sign-in that lets a person allow an app to use their account. The OAuth Client has the portal's exact redirect address, grant type *Authorization Code*, response type *Code* and scopes `openid all`, and the customer sends you its client id and secret. The customer also sets who may use it (**Allowed Roles**), and what each person may see: a **User Permission** on the store limits a store user to their store.

## Run it

```bash
python3 -m unittest discover -s samples/s13_portal/tests -p 'test_*.py'
PORTAL_SHOP=https://shop.example PORTAL_CLIENT_ID=… PORTAL_CLIENT_SECRET=… PORTAL_REDIRECT=https://your.server/callback python3 samples/s13_portal/portal.py
```

## Versions

### 1.0.0

- First version in the kit: a standalone portal with Sign in with iVendNext.
- The app treats a cut-short answer from a retailer's site as an unknown outcome, like a site that cannot be reached, and does not crash.
