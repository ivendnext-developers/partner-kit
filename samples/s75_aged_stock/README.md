# S75: Aged stock (`pp_ags`)

This app lets each store decide what to do with its old stock, has head office approve it, and follows every step until it is done. Every day, at 02:00 on the site's own clock, each store's review lists the items that have sat longer than their item group allows, with the store's stock, the quantity past the age and the oldest unit's age. Each line also suggests a store that sells the item and how many it could take, with each store's room given out once over the whole chain. The store manager picks a treatment for each line, head office approves, and each approved step gets an owner, a date and a to-do. Transfers and write-offs arrive as drafts for a person to submit.

The day's review comes from the site's own *Stock Ageing* report, run by the app's service as the app's user, once for each *Aged after (days)* set on the item groups, so each store sees only its own lines: a store manager never needs the report itself, which in its default layout shows every store.

| Where | What happens |
|---|---|
| **Review** (*Draft*) | the store's aged items, oldest first, at most 200; the store manager picks *Mark down*, *Transfer*, *Return to supplier*, *Write off* or *Keep* per line, and takes **Propose**. A transfer goes to the *Suggested store* unless *To store* names another; *Quantity* left at 0 is what that store could take, or, for anything else, all of the old stock. A line with no treatment is not decided and comes back in the next review |
| **Review** (*Proposed*) | within a quarter of an hour the service writes in the stores and quantities left as they came, so head office reads what will go (sent back, its own figures are 0 again); head office takes **Approve**, or **Send back** with a word in *Head office's note* (the store's reviewer gets a new to-do); give no one both roles, so the person who proposed it is never the one who approves it |
| **Action** (*Open*) | one per approved line that needs doing, owned by the store's reviewer, with an act-by date (a fortnight, unless the store changed it) and a to-do. A transfer is drafted as a Stock Entry (Material Transfer) per destination store, a write-off as one Stock Entry (Material Issue), for no more than the store still has that day (the action's note says when it is less; with none left there is no action, and the review's line says so): submitting the draft moves the stock and finishes the action |
| **Action** (*Done*) | its draft was submitted, or, for a markdown or a return (no draft), its owner closed the to-do or took **Done** (a step with a draft is not offered it). An open action the day after its act-by date e-mails its owner. **Cancel** (the reviewer or head office) drops a step; the item comes back in the next review, and the action says what to do with its draft |

A draft transfer moves stock into another store: it is submitted by someone with the Stock User role who may see both stores (a store manager fenced to their own store may not). An open action follows the store's reviewer: name someone new on the store and its open actions and their to-dos move to them.

An item with an open action, a step done in the last 30 days (a markdown takes time to sell the stock) or a *Keep* still before its *Act by* date is left off the next review. A line not yet decided is always due a fortnight from the day's review.

## The suggested store

For the day's old items the service reads, once for the whole site, what every store sold in the item group's own days (at most 90), what it holds, has requested and has on order, and its maximum. A store is the warehouse of a POS Profile that is not disabled, in the sender's company: a warehouse that ships web orders sells the most of everything and is never suggested.

- **Room** is what a store sold, less what it holds and has coming, up to its maximum, less what is promised to it: open transfers, and every line marked *Transfer*, in a draft review too.
- **It is given out once** (`share` in `ags.py`): the oldest stock first, each line to the store that sold the most of those with room left. Ten stores with the same slow item are not each told the same store could take it. When that store is full the line names the next best, or none.
- **A store that sells what it has itself is told to send none,** or two stores with a remainder each would be told to swap them.
- **A decided line keeps the store and the figure it was decided on** on the nights that follow; the lines not decided are worked out again. Only a line marked *Transfer* holds that room.
- Goods sold at the till count on the day the stock leaves: an order paid now counts when it is handed over.

**Industries:** Grocery, Liquor and wine, Hardware and DIY, Fashion and footwear, Electronics and phones

**When to use it:** a chain holds stock for months and wants each store's decision on old stock recorded, approved and followed to its end, with old stock sent where it sells, instead of a mailed list nobody follows up.

## Start from it

```bash
ivn new acme_aged --from s75
```

## What to change

What a partner usually changes:

- **The rules:** `ags.py`: which items are listed (`candidates`, `MAX_LINES`), the act-by date (`ACT_BY_DAYS`), how long a done step keeps an item off (`DONE_DAYS`), which store is suggested and for how many (`share`, `MOST_DAYS`), the drafts (`drafts_of`).
- **The steps:** the two workflows in `manifest.json` (a second approval above a value, a *Return to supplier* drafted against the receipt).
- **Who is told:** the overdue notification in `manifest.json`.
- **The names:** the record types in `manifest.json`; `AGS_PREFIX` names them for the service.

More: the [recipe](../../recipes/aged_stock.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets, in this order:**

1. On the item groups to review, **Aged after (days)**: 180 on hardware, 90 on a fashion season. A group below takes the figure above it; a group with none is not reviewed (leave dated perishables blank).
2. On each store's warehouse, **Aged stock reviewed by**: the store's manager, a Desk user. Blank: the store is not reviewed; it can still be suggested as a store that sells.
3. The role *Aged stock reviewer* for store managers, each with a user permission on their own store, and *Aged stock approver* for the stock controllers who approve. Give no one both.
4. The first review comes at the next 02:00 on the site's clock; the store manager finds it in their to-dos.

What the app's role may do, and no more:

- on the record types the app adds, read, write and create the reviews and actions (`permissions` in `manifest.json`), and take an action's *Done*;
- from `role_rights`, read Warehouse, Item Group, Company, System Settings (the site's time zone), Item, POS Profile (which stores sell), Stock Ledger Entry (the units sold) and Bin (the stock by store), run the *Stock Ageing* report, and read, create and write Stock Entry (the to-dos it makes are its own, so it needs no right on them).

It never submits a stock entry: a person does, under their own sign-in, and the site's own stock check applies then. With these rights the app's key could change any draft stock entry on the site, and submit none. It reads no customer; the report's rows and the ledger also carry stock values, which it keeps nowhere.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s75_aged_stock/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Set *Aged after (days)* on an item group with stock received long ago, and name a reviewer on the store.
- Sell some of the item at another store, and leave it little stock there.
- After the next daily run, open the review from the reviewer's to-do: the line suggests that store. Pick a treatment per line and take **Propose**.
- As head office, take **Approve**. Within a quarter of an hour the actions, their to-dos and the drafts appear.
- Open a draft transfer, check the quantity on the shelf, change it if you must, and submit it: the next pass sets its action *Done*.

## What it does not do

- It sets no price: a markdown is done the retailer's usual way (a price list, *Price approvals*), then the action is marked done.
- It drafts no supplier return: that needs the receipt it returns against.
- It suggests stores for old stock only. Best sellers that run low in a store are a replenishment's work.
- A *Transfer* typed for more than *Could send* is not refused: head office reads both figures.
- It shows no stock value: the report that has it shows every store to a store user.
- A review lists at most 200 items, oldest first; the rest come as these are decided.
- *Stock Ageing* moved to the background on a very large site answers the app nothing for that store that day: untick *Prepared Report* on it.

## Make it your own

The app's prefix is a setting (`AGS_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A copy moves no records: its first daily run makes each store's review again.

## When the retailer changes the steps

Both workflows are the retailer's to change, and the service stays right when they do (`deciding`, `approved` and `unfinished`): a record in a state it does not know is still open, and one moved on after the app's last state stays finished, by the mark the workflow writes (`finished_as`). How to add a step, and what each part of the service does then: the [recipe](../../recipes/aged_stock.md#when-the-retailer-changes-the-steps).

## Versions

### 0.2.0

- Each old item suggests a store that sells it, with what it sold there and how many more it could take; one store's room is given out once over the whole chain. *Quantity* left at 0 sends that many, or all of the old stock to a store you name yourself.
- A draft is for no more than the store still has on the day it is made; the to-do and the overdue e-mail say to check the shelf before submitting it.
- A step with a draft is finished by submitting the draft: **Done** is offered on the others. A cancelled step lets go of its draft, so the draft can be deleted; so does a step whose item was taken off the draft before it was submitted.
- The daily review no longer writes over a manager who is saving at that moment.
- A review or a step waiting at a state the retailer added is left there: no second review is made of the same stock, and one step the site refuses no longer stops the pass.
- With several retailers, each has its share of a run's time.
- The app is called *Aged stock*; its two roles have plain names.
- **To update a copy:** take `ags.py`, `service/app.py` and `manifest.json` together. The service still serves a site on 0.1.0, whose reviews it makes as before. The update asks for consent once: the app's role gains *Read* on POS Profile, Stock Ledger Entry and Bin. Both workflows change, so on release 26.12.0 steps the retailer added are written over (from 27.1.0 they are kept): add them again. The first night after the update clears the quantities 0.1.0 wrote itself on lines not decided, and on a *Transfer* of all the old stock; a figure somebody typed stays. A review proposed or sent back on the day of the update keeps its full quantities.

### 0.1.0

- First version in the kit: a daily review per store from *Stock Ageing* (the quantity past the item group's days), the store's proposal and head office's approval in a workflow, an action per approved step with an owner, a to-do, drafted stock entries for transfers and write-offs, and an overdue e-mail.
