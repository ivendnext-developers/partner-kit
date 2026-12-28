# Make the integration user for a connected app

A connected app is a program on your server that signs in to a retailer's iVendNext **from outside**, with an API key: a warranty service, a bin-location service, a marketplace bridge. This recipe shows how iVendNext gives that app a separate user that has only the rights it needs. It is for iVendNext Partners, and for the CitiXsys Consulting Team. **Reference implementation:** the integration user the two sample services use (`samples/s1_warranty/service/`, `samples/s2_bins/service/`).

**When to use it.** Rung 2 of the build ladder: a connected app. Try configuration first (pricing rules, promotions, print formats, sale details, permissions). If the work really needs your server, every connected app gets **a separate user**. An app with an event feed gets it from its install. For an app with no feed, the retailer makes it this way. A till key hosted inside the retailer's iVendNext, an embedded app and a manifest do not need one: they run as the cashier, the person booking the sale, or nothing at all.

**The rule in one line.** One connected app = one user, with one narrow role. An app with an **event feed** gets its user from its install (POS version 2.1.0.667). The user is `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it), works through the API only, and has the role `<PREFIX> Integration`. The retailer makes none (see *The app's user* below). The steps below are for an app with **no event feed**. For that app, the retailer's administrator makes the user manually: one desk user, one user license. The retailer decides which apps get a user, what each may do, and when to switch one off.

## Steps (an app with no event feed)

The retailer's administrator does these steps in iVendNext Desk. An app with an event feed does not make its user manually (step 2). Instead:

- the install makes its user and role (below);
- an app that lists `app_user_rights` also gets the user's Retail Permission, *Is Device User*, store rows and Shift Profile, so step 2 is done for you;
- the install gives the role read on every record type the feed follows, and your manifest's `role_rights` carry any further right;
- for a service that the retailer or the maker hosts, the retailer presses **Generate Keys** (step 3).

1. **Give a role the rights the app needs.** The role is for this app alone (Desk → Role Permissions Manager; Desk → Role → New only if no role of that name exists). The install makes, empty, any role that your manifest names anywhere (a permission row, a workflow, a report or a button), so nobody makes it first; a role with your prefix goes at uninstall, and any other name stays the retailer's. Give it only what the app reads and writes. The bin-location sample's role, for example:

   | Record type | Rights |
   |---|---|
   | Item, Customer, Warehouse, Sales Invoice, POS Invoice, Bin (stock balances), POS Profile | read |
   | Comment | read, create |
   | Stock Entry | read, write, create, submit |
   | Serial No; Serial and Batch Bundle | read, write, create (+ submit on the bundle), only if the app books **serialized** stock |
   | the app's record types (from its manifest) | read, write, create, granted by the manifest itself |

   Do not start from an existing role such as Stock User: it carries far more than your app needs.

   **Give read on linked records.** A key needs read on the records that a record links to. A key that read a Purchase Receipt but had no right on Supplier got the answer `403 … does not have doctype access … for document Supplier` (measured on a test site), because the receipt names its supplier. So when a read answers 403 for a linked record type, give the role read on that type and write the reason beside the right; check this for each record type your service follows.

2. **Make one user for the app** (Desk → User → New):
   - an e-mail that names the app, for example `bins-service@yourstore.example`;
   - tick **Is Desk User**. iVendNext refuses a manually made user that is neither a desk user nor a device user (a till or a handheld), so a manually made user is never the API-only kind (the user that the install makes for an event feed is);
   - give it only the role from step 1;
   - set no password. The user never signs in to Desk: only its API key is used.

3. **Generate its API key and secret** (User → Settings → API Access → **Generate Keys**). The secret is shown **once**. Put it straight into your service's secret store. Every request then carries:

   ```
   Authorization: token <api key>:<api secret>
   ```

4. **Know what the key can do.** On a product before 2026-09-30, every desk user, the app's user included, also had iVendNext's **Workspace Manager** role. That role lets a user change the shared Desk workspaces. With it, the key could put content on a shared workspace that runs in the browser of whoever opens it, an administrator included. So on such a product a connected app's key **can do what an administrator can**. Since 2026-09-30 only a System Manager gets that role, so an app's user that has only the role from step 1 does not have it; the manifest installer refuses an integration user given it (`guide/07_manifests.md`). What the key can do is the retailer's choice when it connects the app. Keep the key in a secret store, never in code or chat, and rotate it at any doubt (step 6).

5. **Prove the key, and prove its limits:**

   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: token $KEY:$SECRET" \
     "$BASE/api/resource/Item?limit_page_length=1"          # 200
   curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: token $KEY:$SECRET" \
     "$BASE/api/resource/Journal%20Entry?limit_page_length=1" # 403: outside the role
   curl -s -o /dev/null -w '%{http_code}\n' "$BASE/api/resource/Item?limit_page_length=1"  # 403: no key
   ```

   The request collection checks the same two refusals (files `17_refused_outside_role` and `18_refused_without_key`). Run it with curl and jq only: `BASE=… KEY=… SECRET=… bash api/collection/run.sh`.

6. **Rotate or revoke the key.** To rotate it (a person who saw it leaves, or on a schedule), press **Generate Keys** again. The old secret is refused (`401`) at once, and the new one works (`200`). Update your service's secret store in the same change. To switch the app off, the retailer **disables the user**: its key is refused within seconds (`401`), and works again when the user is enabled. Deleting the user, or generating new keys and keeping the secret, ends the key for good.
   ⚠ **Some users cannot be deleted:** a user that has taken a workflow step. iVendNext keeps a record of every step taken (a *Workflow Action*), naming the user and the role that took it; a completed one is visible to the site's Administrator alone, so no partner key can find and clear them, and iVendNext answers *"linked with Workflow Action"*. For such a user, switch the app off by disabling the user and the role. A later setup run switches them back on. The site's Administrator can delete them if the retailer wants them gone.

## The app's user (an app with an event feed)

From POS version 2.1.0.667 the install of an app whose manifest lists an event feed makes the feed's record, switched on, and **a separate user for the app**, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it), named on it as the user the service reads as. Nobody chooses that user and nobody asks iVendNext support to set it. A user an earlier install made keeps its address and an update finds it, so read the user from the registration's `application_user`, and never build the address in code.

- **One role.** The user has the role `<PREFIX> Integration` alone (made empty if the manifest does not declare it). The install gives that role **read** on every record type the feed follows (the consent says *Reads: …*), from POS build `2.1.0.691`; any further right is a `role_rights` entry in the manifest ([the manifest recipe](manifest.md)), never a request to the retailer's administrator. The feed's record types are on from the install. Nobody can give the user a password or another role.
- **API only.** The user can never sign in to Desk, even with a password. The product marks it as an app's user, never a person's, by its address.
- **Its key.** For an app that CitiXsys hosts, the retailer's site hands over the key itself, after the install or an update. *Connect again* is only for when the site could not reach the app, or a key was lost or changed. For an app you host yourself, the retailer presses **Generate Keys** on the user (User, API Access) and hands you the key.
- **The uninstall** removes the feed, then the user and its key. While an open check or another record of the till still names the user, it stays, switched off, with no role, password, key or till grant; a reinstall takes it up again, and a fresh key comes at connect or by *Generate Keys*. Disabling the user stops its key within seconds, and a check of the app is then down at every till, so its *When the service is down* decides each sale: to cut an app off, the retailer uninstalls it.
- **The retailer's user limit.** Whether a site's user license counts this user is the hosting's decision, not yet confirmed. Until it is confirmed, a site at its user limit refuses the install with *"This site's licence has no room for another user, so the app's own user ⟨email⟩ could not be made. Ask iVendNext support to raise the site's user count, then install again."* and removes what it made.
- **An app installed before 2.1.0.691** gets its reads at its next update, or, for an app CitiXsys hosts, when *Connect again* is pressed on its package.
- **An app installed before 2.1.0.667** gets its user at its next version, only if its feed names no user (a user the retailer already named on the feed is kept, with its key), or when it is installed again.

A developer on their sandbox who wires a registration by script (not from a manifest install) can name the user with one request, signed in as the site's administrator:

```
PUT /api/resource/Registered%20Application/<registration name>
{"application_user": "<the app's user e-mail>"}
```

## What is refused, and why

- **An API-only user made manually.** A user made in Desk must be a desk user or a device user, so a manually made integration user takes a desk user and its license. The user that the install makes for an app with an event feed is the API-only kind: it works through the API and can never sign in to Desk.
- **Enforced scopes** for a server-to-server sign-in are not available today. The API key plus a narrow role is the boundary, so keep the role narrow.

## When your service is down, and when the till is offline

The user does not change either. If the key is revoked or rotated without your service knowing, every call answers `401`. Alert on it, and do not retry it in a loop. Till sales made offline reach you when the till syncs, through your webhooks (`recipes/webhook_receiver.md`).

## What we would like to improve

- A server-to-server sign-in whose scopes are enforced against record types.
- Stop every desk user, integration users included, from listing every user on the site.

## Technical notes

### Making the user from a script

Over the record API (`POST /api/resource/User`), step 2's *Is Desk User* tick is the field `custom_is_desk_user`: set it to `1` on the new user. Without it iVendNext refuses the user: *"Select at least one option: 'Is Desk User' or 'Is Device User'."* (Sample S8's `rollout.py` does this.)

### What was proven where

- The reference integration user is our test bench's, which the two sample services use (`samples/s1_warranty/service/`, `samples/s2_bins/service/`), proven on the bench.
- On our test bench the steps were made by a setup script that writes the same records, and each result was then measured against the live record API.
- Workspace Manager since 2026-09-30: engine commit `d52056c` gives it to a desk user only as a System Manager (`ivendnext_pos/doc_events/user.py`, read at the bench's engine pin `f7afcfb61`); the manifest installer refuses an integration user given it, `guide/07_manifests.md` (the older engine simulated). Measured on the bench at its earlier pin (`ivendnext_pos` `457ba607d`, without that commit; 2026-10-03): with the role, the key could put content on a shared workspace that runs in the browser of whoever opens it, an administrator included. Not measured: whether a key without that role can reach an administrator's browser another way.
- Key rotation, **measured on the bench:** the old secret is refused (`401`) at once, and the new one works (`200`).
- Disabling the user: its key is refused within seconds (measured on our test bench and on release 26.12.0, 2026-12-28). Before iVendNext version 16 the key still signed in.

### Tests

- `api/collection/run.sh` (curl and jq only) signs in with the key and checks both refusals: `BASE=… KEY=… SECRET=… bash api/collection/run.sh`.
- The measurements above, of what the Workspace Manager role allows and of key rotation, were taken on our test bench.
