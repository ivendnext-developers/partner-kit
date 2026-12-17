# S75: Aged stock decisions by store (`pp_ags`)

This app lets each store decide what to do with its old stock, has head office approve it, and follows every step until it is done. Every day, at 02:00 on the site's own clock, each store's review lists the items that have sat longer than their item group allows, with the store's stock, the quantity past the age and the oldest unit's age. The store manager picks a treatment for each line, head office approves, and each approved step gets an owner, a date and a to-do. Transfers and write-offs arrive as drafts for a person to submit.

The day's review comes from the site's own *Stock Ageing* report, run by the app's service as the app's user, once for each *Aged after (days)* set on the item groups, so each store sees only its own lines: a store manager never needs the report itself, which in its default layout shows every store.

| Where | What happens |
|---|---|
| **Review** (*Draft*) | the store's aged items, oldest first, at most 200; the store manager picks *Mark down*, *Transfer* (with the store it goes to), *Return to supplier*, *Write off* or *Keep* per line, and takes **Propose**. A line left blank is not decided and comes back in the next review |
| **Review** (*Proposed*) | head office takes **Approve**, or **Send back** with a word in *Head office's note* (the store's reviewer gets a new to-do); give no one both roles, so the person who proposed it is never the one who approves it |
| **Action** (*Open*) | one per approved line that needs doing, owned by the store's reviewer, with an act-by date (a fortnight, unless the store changed it) and a to-do. A transfer is drafted as a Stock Entry (Material Transfer) per destination store, a write-off as one Stock Entry (Material Issue): submitting the draft moves the stock and finishes the action |
| **Action** (*Done*) | its draft was submitted, or, for a markdown or a return (no draft), its owner closed the to-do or took **Done**. An open action the day after its act-by date e-mails its owner. **Cancel** (the reviewer or head office) drops a step; the item comes back in the next review |

A draft transfer moves stock into another store: it is submitted by someone with the Stock User role who may see both stores (a store manager fenced to their own store may not). An open action follows the store's reviewer: name someone new on the store and its open actions and their to-dos move to them.

An item with an open action, a step done in the last 30 days (a markdown takes time to sell the stock) or a *Keep* still before its *Act by* date is left off the next review. A line not yet decided is always due a fortnight from the day's review.

**Industries:** Grocery, Liquor and wine, Hardware and DIY, Fashion and footwear, Electronics and phones

**When to use it:** a chain holds stock for months and wants each store's decision on old stock recorded, approved and followed to its end, instead of a mailed list nobody follows up.

## Start from it

```bash
ivn new acme_aged --from s75
```

## What to change

What a partner usually changes:

- **The rules:** `ags.py`: which items are listed (`candidates`, `MAX_LINES`), the act-by date (`ACT_BY_DAYS`), how long a done step keeps an item off (`DONE_DAYS`), the drafts (`drafts_of`).
- **The steps:** the two workflows in `manifest.json` (a second approval above a value, a *Return to supplier* drafted against the receipt).
- **Who is told:** the overdue notification in `manifest.json`.
- **The names:** the record types in `manifest.json`; `AGS_PREFIX` names them for the service.

More: the [recipe](../../recipes/aged_stock.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets, in this order:**

1. On the item groups to review, **Aged after (days)**: 180 on hardware, 90 on a fashion season. A group below takes the figure above it; a group with none is not reviewed (leave dated perishables blank).
2. On each store's warehouse, **Aged stock reviewed by**: the store's manager, a Desk user. Blank: the store is not reviewed.
3. The role **PP AGS Reviewer** for store managers, each with a user permission on their own store, and **PP AGS Approver** for the stock controllers who approve. Give no one both.
4. The first review comes at the next 02:00 on the site's clock; the store manager finds it in their to-dos.

What the app's role may do, and no more:

- on the record types the app adds, read, write and create the reviews and actions (`permissions` in `manifest.json`), and take an action's *Done*;
- from `role_rights`, read Warehouse, Item Group, Company, System Settings (the site's time zone) and Item, run the *Stock Ageing* report, and read, create and write Stock Entry (the to-dos it makes are its own, so it needs no right on them).

It never submits a stock entry: a person does, under their own sign-in, and the site's own stock check applies then. With these rights the app's key could change any draft stock entry on the site, and submit none. It reads no customer; the report's rows also carry stock values, which it keeps nowhere.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s75_aged_stock/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Set *Aged after (days)* on an item group with stock received long ago, and name a reviewer on the store.
- After the next daily run, open the review from the reviewer's to-do: pick a treatment per line and take **Propose**.
- As head office, take **Approve**. Within a quarter of an hour the actions, their to-dos and the drafts appear.
- Open a draft transfer, check it and submit it: the next pass sets its action *Done*.

## What it does not do

- It sets no price: a markdown is done the retailer's usual way (a price list, *Price change approvals*), then the action is marked done.
- It drafts no supplier return: that needs the receipt it returns against.
- It shows no stock value: the report that has it shows every store to a store user.
- A review lists at most 200 items, oldest first; the rest come as these are decided.
- *Stock Ageing* moved to the background on a very large site answers the app nothing for that store that day: untick *Prepared Report* on it.

## Make it your own

The app's prefix is a setting (`AGS_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A copy moves no records: its first daily run makes each store's review again.

## Versions

### 0.1.0

- First version in the kit: a daily review per store from *Stock Ageing* (the quantity past the item group's days), the store's proposal and head office's approval in a workflow, an action per approved step with an owner, a to-do, drafted stock entries for transfers and write-offs, and an overdue e-mail.
