# S82: Cycle count planner (`pp_ccp`)

This app gives each store a short list of items to count every week, on its iVendNext Handheld, once head office releases it. Items with negative stock come first, up to half the list; then the items with the most stock value that have gone longest without being asked for or counted. A stock controller checks the lists, changes them if needed and releases them together, or makes a list of chosen items by hand.

A released list becomes one count request: a draft Stock Reconciliation given to the store's counters, which is what iVendNext Handheld shows under *The back office asked for a count*. The request is never the count. The store counts on the Handheld as it always does; the app clears the request after a week and shows which items had a difference.

| Where | What happens |
|---|---|
| **Count list** (*Proposed*) | the service looks every night, from 02:00 on the site's own clock, and makes one a week for each store that names its counters: at most *Items to count a week* items (25 when blank). Not released by the next week, it is made afresh |
| **Count list** (*Released*) | after **Actions** → **Release**, within 15 minutes, the request is on the counters' Handheld and *Sent on* is filled in. If the site refuses it, *Problem* says why in the site's own words, the *Count planners* get an e-mail, and it is tried again every 15 minutes |
| **Stock Reconciliation** (draft, *Count list* filled) | the request. Every line has a quantity that means nothing and a rate of 0, written out: iVendNext refuses to submit it, for the administrator too. It is deleted after seven days, or once the store's next weekly list is sent |
| **Count list**, the next morning | *Difference posted* and the units on each item a count changed. Once the request is cleared the others read *No difference posted*: they matched or were not counted, and the app can't tell which |

![Three stores' count lists on our test bench: two Proposed, and Harbor Lane's Released, with the time it was sent and two differences posted](screenshots/01_count_lists.png)

![Harbor Lane's list the next morning: a glass jug with negative stock first, then five items by stock value; the cast iron pan reads Difference posted, +1, and the copper kettle -2](screenshots/02_count_list_results.png)

**Industries:** Grocery, Thrift and resale

**When to use it:** head office wants every store to count a few items each week, the ones most likely to be wrong and the ones worth most, without typing a list a store.

## Start from it

```bash
ivn new acme_counts --from s82
```

## What to change

What a partner usually changes:

- **The rule:** `ccp.py` `propose`: which items come first (sales, shrinkage, an item group's own turn), `REST_DAYS`, `WEEKS_MAX`, the half kept for negative stock.
- **The steps:** the workflow in `manifest.json`. The retailer can add a step of their own too: the service sends a list once the workflow has written its mark, whatever the states are called.
- **How long a request stays:** `REQUEST_DAYS`.
- **The names:** the record types in `manifest.json`; `CCP_PREFIX` names them for the service.

More: the [recipe](../../recipes/cycle_count_planner.md).

**Who needs a licence:** a Desk user for each person who releases the lists; the counters are the store's iVendNext Handheld users.

**The customer sets, in this order:**

1. The role **Count planner** (`PP CCP Planner`) for the people who release the lists.
2. As *Item Manager*, on each store's warehouse, **Counts go to** (the people who count there) and, if 25 is not right, **Items to count a week**. A store with nobody named gets no list.
3. On iVendNext Handheld, that each of them can choose that store and open *Stock Take*. If not, they need the store on their User record, a *Retail Permission* with *May Look Up Stock* and *May Post Stock Documents*, and a role that may make a stock count, such as *Stock Manager*.
4. The first lists are in **Count list** the next morning. Each week, tick them, then **Actions** → **Release**.

What the app's role may do, and no more:

- on the record types the app adds, read, write and create the count lists (`permissions` in `manifest.json`);
- from `role_rights`, read Warehouse, Item, Bin (stock) and System Settings (the site's clock and first day of the week), and read, create, write and delete Stock Reconciliation. The to-dos it makes are its own, so it needs no right on them.

It never submits or cancels. It deletes only a draft that it has just read with *Count list* filled. When it makes a request, the site answers with the whole request, each item's balance and unit cost included; it keeps none of it, and reads no customer, supplier or sale.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s82_cycle_count_planner/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s82_cycle_count_planner/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- On a store's warehouse, fill in *Counts go to* with a Handheld user, then run `python3 service/app.py --lists service/.env.local`: the store's *Count list* is there, *Proposed*.
- Take **Release**, then run `--pass`: the list has *Sent on*, and the request is on that person's Handheld.
- Open the draft Stock Reconciliation and press **Submit**: *Valuation Rate required for Item …*.
- Count one of the items on the Handheld with a difference, then run `--lists` again: the item reads *Difference posted*.

## What it does not do

- It holds no count for approval: iVendNext Handheld posts a count at once.
- It can't tell an item that matched from one nobody counted: a count with no difference leaves no record. For the same reason, an item the store counted by itself and found right may still be asked for.
- It never asks for items tracked by serial number or batch, disabled, past their end of life or provided by a customer. An item with little stock value may never come up: add it by hand.
- A list released by mistake is taken back in Desk: someone with the role *Stock Manager* deletes its count request, and then the list can be deleted too. The app doesn't send it again.
- Requests still open when the app is removed stay behind as drafts nobody can submit: delete the drafts with *Count list* filled first.
- Two counters named on one store both see the request, and it stays after it is counted: agree in the store who counts it.

## Make it your own

The app's prefix is a setting (`CCP_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A copy moves no records: its first night makes each store's list again.

## Versions

### 0.1.0

- First version in the kit: a weekly count list a store from its stock (negative stock, then stock value by weeks since last asked or counted), released in a workflow the retailer can change, sent to the store's counters on iVendNext Handheld as a request that can't be posted as stock, cleared by the app, with each item's difference.
