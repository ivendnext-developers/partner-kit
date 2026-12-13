# S31: Parent item groups in coupons and promotions (`pp_pgx`)

A retailer sets up a coupon for *Supplements* and expects it to cover every supplement. But the till's coupon and promotion engines match only the item group that an item is in. This sample's service runs outside the retailer's iVendNext. It writes the parent group out as its child groups, and keeps the list complete: when someone saves the coupon or promotion, and when someone adds a new group under the parent. The rows appear a few seconds after the save, not in the same save. The service reports a promotion's buy and get rows, and never writes them out.

**What is in it:** a service that writes a parent item group in a coupon or a promotion out as its child groups.

**Industries:** Beauty and cosmetics

## Start from it

```bash
ivn new acme_groups --from s31
```

## What to change

What a partner usually changes:

- **Which rows a record needs:** `groups.py`, the core. It has no side effects and knows nothing about any retailer.
- **The feed and the writes:** `expander.py`, the service: the feed, the record API and the ownership store.
- **Which record types it watches:** the feed registration *PP PGX Groups* in `manifest.json` (Coupon, Promotion Bonus Buys Master, Item Group).
- **The state file:** `state/pgx.sqlite` lists the rows the service added. Keep it. Without it, the service treats child rows that a person added as rows that it added.

More: the [recipe](../../recipes/parent_groups.md).

**The app's role needs:** nothing from the retailer's administrator. The install makes the role *PP PGX Integration* and a user for the app, and gives the role read on Item Group, Coupon and Promotion Bonus Buys Master, the three record types the feed follows. The manifest's `role_rights` add write on Coupon and on Promotion Bonus Buys Master. **Needs POS build `2.1.0.691` or later:** on an earlier site, the install warns that `role_rights` is unknown and skips it. It then gives the feed's user no read right, so the events wait. The service's log names the record type that the site refused to let it read (`ivn logs`) ([What goes where](../../guide/07_manifests.md#what-goes-where)).

## Run it

```bash
ivn check
ivn try
```

Try does not run the service, so run it yourself from your computer or a scheduler. Run it from `service/pgx/` in the app you made, with the key of a separate user that has your app's role ending *Integration* (your prefix, then Integration). Press *Generate Keys* on that user to get the key: `PGX_KEY=… PGX_SECRET=… python3 expander.py run --base https://shop.example --state state/pgx.sqlite --watch 15`. Run this once for the coupons and promotions that already exist: `PGX_KEY=… PGX_SECRET=… python3 expander.py reconcile --base https://shop.example --state state/pgx.sqlite`.

## Try it at the till

- Try installs the app but does not run its service. On the tried site, make a separate user for yourself, give it your app's role ending *Integration* (your prefix, then Integration) and press *Generate Keys* on it; then run the service as [Run it](#run-it) says, with `--base https://<the tried site>`.
- In Desk, save a coupon whose get row names a parent item group with child groups (or a promotion that excludes one): within seconds, it has a row for each child group.

## Versions

### 0.2.2

- A *What is in it* line, so *Made* says what the app has. *Try it at the till* says that Try does not run this service, how to run it against the tried site, and what you then see. Its card on *New app* says it is your service outside iVendNext, as S26's and S27's do, not settings in Desk. Its needs card's door is *Outside app*, and the configuration card *Prices, promotions and coupons* no longer names S31 as its sample. Words only.

### 0.2.1

- *Run it* gives the command that keeps the groups written out, and says Try does not run it. Words only; no service or rule changes.

### 0.2.0

- Write on Coupon and on Promotion Bonus Buys Master moves into the manifest (`role_rights`), and the install gives the feed's user its reads, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 0.1.0

- First version in the kit: parent item groups in coupons and promotions.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
