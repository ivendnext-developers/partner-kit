# S84: Store groups (`pp_grp`)

This app gives a retailer groups of stores (a region, a format, the airport stores) that its promotions and coupons follow. The promotions user names a group once and picks groups on a promotion or a coupon. The app's service then keeps that record's store list equal to the groups' stores, for good: a store that joins a group joins every promotion and coupon of the group within a few minutes, and one that leaves goes from them. The cashier sees nothing new. The till prices from the store list, as it does for stores typed by hand, online and offline.

iVendNext matches a promotion or a coupon to a store by an exact row in its *Applicable Source* table, one row a store. Nothing in the product groups stores for that, so each new store is a hunt through the live promotions.

The service works by five rules, and keeps no list of its own:

- **It marks the rows that follow a group.** Each row it writes carries the store a second time, in *Group's store*. A row counts as the group's only while the two are equal, so a row that someone retypes to another store is theirs from then on.
- **A row for a store of the groups is the group's**, whoever typed it. A group's store that a person deletes from one promotion comes back.
- **A marked row whose store has left the groups goes.** A store that a person typed, and that is in none of the groups, stays.
- **A promotion or coupon that names no group is never written**, and nor is one that ended two days ago or more. One that is only switched off is kept in step, because that is how a promotion is prepared.
- **A read that did not bring everything changes nothing**, and a person's save always wins over the service's.

**Industries:** every industry

**When to use it:** a retailer that runs promotions or coupons at some of its stores, by region or by format, and opens, closes or moves stores.

## Start from it

```bash
ivn new acme_store_groups --from s84
```

## What to change

What a partner usually changes:

- **What follows a group:** `RECORDS`, `TABLE` and `ROW` in `store_groups.py`. Another record type that lists its stores one row each can follow the same groups. It needs the multi-select on the record type, the mark on its row table, the rights, and a place on the feed, which an update cannot add to: decide it before the first install.
- **Which stores belong:** `plan` in `store_groups.py`, the whole rule in one function.
- **When an ended record is left alone:** `ENDED_DAYS`.
- **Who keeps the groups:** the rights on *PP GRP Store Group* in `manifest.json` (Retail Manager and System Manager, the roles that change promotions).
- **How often it runs:** `schedule` in `app.json`.

More: the [recipe](../../recipes/store_groups.md).

**Who needs a licence:** a Desk user for each person who uses it. The app itself needs none.

**The customer sets, in this order:**

1. In Desk, open **Store Group** (search for *Store Group*), make a group and add its stores. Whoever can pick a store on a promotion can pick one here. On release 26.12.0 a person whose only role is *Retail Manager* cannot (*Insufficient Permission for Warehouse*): give them a role that reads stores too, such as *Retail Cashier*.
2. On a promotion or a coupon, under **Applicability**, pick its **Store groups**, add one of their stores to *Applicable Source* (iVendNext wants at least one), and save.

![A promotion that names the group Coast stores: its three stores, each with Group's store filled, and one store a person typed](screenshots/01_promotion.png)

![The store group: its three stores](screenshots/02_store_group.png)

What the app's role may do, and no more: read and write its own store groups, promotions and coupons. The right covers the whole promotion; the service asks only for its dates, its groups and its store rows, and saves only the store rows.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s84_store_groups/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s84_store_groups/tests/canaries.py` (each rule that can fail, removed one at a time).

On your own server, run the two passes on a schedule of your own, with the site's address and the app's user's key in the env file:

```bash
python3 service/app.py --feed service/.env.local      # every minute
python3 service/app.py --compare service/.env.local   # every 15 minutes
```

**Hosted, for many retailers:** `service/app.py` with `app.json` is the same service as a function with two schedules. Set `IVN_LIBRARY_APP` and `GRP_PREFIX` (your prefix). The App library's *Store groups* is this sample, hosted.

## Try it

- Try installs the app but does not run its service. On the tried site, make a separate user for yourself, give it your app's role *Store groups service* (your prefix, then *Integration*) and press *Generate Keys* on it; then run the service as [Run it](#run-it) says.
- Make a store group of three stores. On a promotion, pick the group, add one of the stores and save. Run `--feed`: the other two stores are on the promotion.
- Take one store out of the group and run `--feed` again: it has left the promotion.

## What it does not do

- The stores arrive within a few minutes of the save, not with it: set a promotion up before the day it starts.
- It does not leave out one store of a group on one promotion: pick a group without that store.
- It does not check what a group holds: a warehouse that sells nothing matches no sale.
- It does not merge two rows for one store, which a merge of two stores can leave: both go when the store leaves the group.
- A till that is offline uses the stores it had when it last connected.
- An approval step that you add to *Store Group* does not hold a change back: the service follows a group as it is saved.
- Taking every group off a promotion stops the app from following it; its stores stay as they are. So does uninstalling the app.

## Make it your own

The app's prefix is a setting (`GRP_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. To move a retailer to your copy, make the groups again in it and pick them on the promotions: the store rows are the promotions' own and stay.

## Versions

### 0.1.1

- **A retailer whose site is down holds up nobody else's promotions and coupons.** The hosted service took its retailers one after another, and waited a minute for a site that did not answer. It now serves 16 side by side.

### 0.1.0

- First version in the kit: store groups on promotions and coupons, the mark on each store row, a pass over the event feed every minute and a compare of every promotion and coupon that names a group every 15 minutes, and *Could not update* on the store group for a save that iVendNext refused.
- Manifest 0.1.1 (words, and one list column): the help under *Store groups* starts with the step that a first-time user misses, because iVendNext refuses the first save with no store in *Applicable Source*, whatever groups are picked. *Group's store* says that the app fills it in. *Could not update* is no longer a column of the group list, where an empty column with that heading read as an error: it shows on the group when it has something to say.
