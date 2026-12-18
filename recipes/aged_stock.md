# Aged stock decisions by store

Let each store decide what to do with its old stock, have head office approve it, and follow each step to its end. Sample: [S75](../samples/s75_aged_stock/README.md).

iVendNext's *Stock Ageing* report shows how old each store's stock is, but nothing records what the store will do about it, who approved it, or whether it was done. This app reads the report for each store, keeps the store's decision on a record of its own, and follows it.

**Who needs a licence** for *Aged stock decisions by store*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Add a field on Item Group for the days after which stock counts as aged (a group below takes the nearest figure above it: read the groups' `lft` and `rgt`), and one on Warehouse for the store's reviewer.
2. Make a *Review* record type with a child table of lines (item, stock, the quantity past the age, the oldest unit's age, the treatment, the quantity, the store a transfer goes to, the act-by date), and a workflow: the store's *Propose*, head office's *Approve* and *Send back*. A step's condition can read the review's own lines, for example that every transfer names its store. Give *To store* `ignore_user_permissions`, so a store-fenced user can name another store.
3. Each day, at an hour before the stores open on the site's own clock (a schedule every hour that works only at that hour), run *Stock Ageing* as your app's user (`ivendnext_mpos.api.v1.run_report`, with the right to run it in `role_rights`), for one store at a time and once for each distinct number of days, with that number as the report's one age boundary: its `range2` column is then the quantity older than it. Run it on the site's own date (its time zone), or stock booked since is left out.
4. Keep one open review per store: refresh a draft one with the day's figures and keep the store's decisions; leave a proposed one alone.
5. When a review is approved, make one *Action* per line that needs doing, with an owner and a to-do, and draft the stock entries a person submits: a Material Transfer per destination store, a Material Issue for the write-offs. An action is done when its draft is submitted or its owner closes the to-do.
6. A notification *Days After* the act-by date e-mails the owner of an action still open.

## The review

The store manager opens the review from their to-do, picks a treatment per line and takes **Actions** → **Propose**. Head office takes **Approve** or **Send back**. Each action's to-do tells its owner what to do; a drafted stock entry is opened from the action, checked and submitted.

## Limits

- The app never submits: a person submits each draft, and the site's own stock check applies then.
- A markdown is done the usual way; a supplier return needs its receipt and is not drafted.
- *Stock Ageing* made a prepared report answers no rows: untick *Prepared Report* on it.

## Make it your own

The prefix is a setting (`AGS_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually adds a value threshold for a second approval, a drafted price change for markdowns, or a supplier return against its receipt.
