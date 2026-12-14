# "Sign in with iVendNext" for a partner app

This recipe lets the users of a partner app sign in with **their iVendNext account**. The app runs outside the retailer's iVendNext: a web page, a mobile app or a portal. Every call the app then makes runs with that person's permissions **and nothing more**. The recipe uses the standard **authorization code flow with PKCE** (S256). OAuth is the standard way for an app to act for a signed-in person, and PKCE (Proof Key for Code Exchange) is the part of it that makes a stolen code useless. The reference is `tools/sign_in/signin_flow.py` (Python, standard library only).

**When to use it:** your app acts for a named person in the retailer's iVendNext, not for a shared integration user.

## 1. The retailer registers your app (once)
The retailer's administrator creates an **OAuth Client** for you, with:
- the app's name;
- **your exact redirect address(es)**;
- grant type *Authorization Code*, response type *Code*;
- scopes `openid all`.

They give you its **client id** and its **client secret**. Optionally, *Allowed Roles* limits which of the retailer's users may sign in to your app. Keep the secret on your server and send it (§4); do not rely on it alone.

## 2. The flow
1. Your app makes a random **verifier** (43–128 characters) and its **challenge** = base64url(SHA-256(verifier)), and a random **state**. Keep both on your side for this sign-in.
2. Read the shop's sign-in addresses once from its standard discovery document, `https://<shop>/.well-known/oauth-authorization-server` (`authorization_endpoint`, `token_endpoint`, `revocation_endpoint`, `userinfo_endpoint`), and never type them in. Send the person's browser to the `authorization_endpoint` with `client_id`, `response_type=code`, `redirect_uri`, `scope=openid all`, `state`, `code_challenge`, `code_challenge_method=S256`.
3. The person signs in to iVendNext **with their account**. iVendNext sends a person who is not yet signed in to the retailer's sign-in page first. iVendNext then shows an **Allow / Deny** page that names your app, with two exceptions:
   - a client set to skip the page asks nobody;
   - where the retailer's *OAuth Provider Settings* say *Auto* (on a newer release, also where *OAuth Settings* has *Skip Authorization* ticked), iVendNext skips the page while a token is active. On one release, that happens once any token is active anywhere in the retailer's iVendNext. On a newer release, it happens only for a person who already has an active token for your app.
4. On Allow, iVendNext redirects to your redirect address with `code` and the **same** `state`. If `state` is not the one you sent, **refuse the callback**.
5. Your server exchanges the code at the `token_endpoint` (form fields: `grant_type=authorization_code`, `code`, `redirect_uri`, `client_id`, **`code_verifier`**, and, from a server, `client_secret`). You get an `access_token` (and a `refresh_token`).
6. Every call then carries `Authorization: Bearer <access_token>` and runs **as that person**. The `userinfo_endpoint` names them and their roles.

## 3. What is refused, and why
iVendNext refuses each of these, so a replayed code or a revoked token gets nothing (section 4: always use PKCE):
- a code exchanged with a **wrong** verifier, or **no** verifier, even with the right client secret;
- a code used a second time (a code works once);
- a redirect address your app did not register (it gets no code);
- a token after it was revoked;
- a call for something the person may not read (a 403).

## 4. ⚠ Always use PKCE, and send the secret too
On this build, the token endpoint **does not check the client secret**. So for a partner app, PKCE is **the only protection** that makes a stolen code useless. Use it for every sign-in, from every kind of app. An app with a server keeps the secret on the server, never in a page, a mobile app or a log. It sends the secret with the code exchange and the revoke. iVendNext ignores the secret today, and an app that leaves it out stops working the day iVendNext starts checking it. Do not rely on the secret alone until then.

## 5. Your duties
- Keep tokens on your **server**, never in a page's storage; refresh them there.
- Ask for the person's consent on **your** side for anything you store about them.
- Revoke the token when the person signs out of your app (the `revocation_endpoint`, form fields `token`, and from a server `client_id` and `client_secret`).
- The token is the person's **whole account**, writes included, whatever your app reads; it lasts an hour on this build. On one release, disabling a person does not end a token already issued; on a newer one it does.
- Use the retailer's address over HTTPS only, and follow no redirect with a token.

## Technical notes

**Proven** on our test bench on 2026-10-04: 15 checks, every one passing, and one measurement (§4). The table groups the 15 checks into nine rows.

### What was proven on the bench
| | Checks | Result |
|---|---|---|
| A guest is sent to the retailer's sign-in page first, and signs in to their account | 2 | ✅ |
| The Allow/Deny page is shown; Allow returns a code and the same state to the registered address | 2 | ✅ |
| Code + verifier → a token, **no client secret sent** | 1 | ✅ |
| The token acts as that person; the profile names them and their roles (a Retail Cashier) | 2 | ✅ |
| …reads what they may read (items) and is refused what they may not (the error log: 403) | 2 | ✅ |
| A revoked token works no more | 1 | ✅ |
| A code exchanged with a **wrong** verifier, with **no** verifier, or with no verifier and the right client secret, is refused | 3 | ✅ |
| A code works once | 1 | ✅ |
| A redirect address the app did not register gets no code | 1 | ✅ |

### The measurement behind §4
On this build a code issued **without** PKCE was exchanged with a **wrong** secret and a token came back.

### Limits, stated
- Our test bench is reached over plain HTTP on a private network; a real site is HTTPS.
- A script played the person's browser: it signed in with the persona's password and pressed Allow. No person looked at the pages. The script presses Allow the way the page sends it: on one release, a button that sends the browser on; on another, a form posted with the page's token. Your app does neither: Allow is the retailer's page, in the person's browser.
- The refresh token was issued but not exercised. *Allowed Roles* was exercised later, by S13 (`recipes/portal.md`): a user outside the roles is stopped at the retailer's Allow step.
