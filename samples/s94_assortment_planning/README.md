# S94: Assortment planning (`pp_rng`)

A chain decides which items each store sells, and from when to when. Today that plan is often a spreadsheet, and somebody types it into reorder levels item by item and store by store. This app keeps the plan in iVendNext Desk and carries it into ordering. A merchandiser plans for *store clusters*, one person approves, and then each new item gets its reorder level in time, each item that leaves stops being ordered, and each store is told.

It decides **which** items a store orders. **How many** stays with the retailer's own report *Reorder Levels by Store*: the app reads its figures and never works one out.

| Where | What happens |
|---|---|
| **Store cluster** | a name and its stores (*Flagship*, *Main street*, *Small*). **Read sales** puts each store's sales of the category beside it, as a week's sales |
| **Range change** | items to add or take out, for a cluster or one store, with their days. A new item names a similar one. **Send for approval** works the change out: how many stores get a level, on which day, and where nothing would be ordered. One person approves or rejects |
| **Range line** | the plan itself: which item, which cluster or store, from when to when. Only an approved change writes it. It exports as any Desk list does |
| **Store range notice** | one for each store and change: what joins, what leaves, and what became of each size. It goes to the store's own e-mail address once the change is approved. **Draft the order** drafts what the store's levels call for today |

![A range change waiting for approval: what needs a look, the day the first reorder level starts, and how the site orders](screenshots/01_range_change.png)

![A store's notice: what joins its range and what leaves, each with its day](screenshots/02_store_notice.png)

**Industries:** Grocery, Hardware and DIY, Fashion and footwear

**When to use it:** stores of one chain sell different items, and new and dropped lines reach some of them late.

**It needs iVendNext release 27.1.0.** Release 26.12.0 has neither the report nor the way to write a level that this app uses.

## Start from it

```bash
ivn new acme_range --from s94
```

## What to change

What a partner usually changes:

- **Where a new item's level comes from:** `Likeness` in `rng.py`. It takes the similar item's figure at the store, else the lowest of the cluster's other stores.
- **What a color is:** `COLOR` in `rng.py` knows a color attribute by its name in seven languages. A retailer that names it otherwise adds its word.
- **How far ahead a level starts:** `AHEAD` in `rng.py`, two days before the lead time.
- **Who approves:** the workflow, which the retailer can change too (below).
- **The names:** the record types in `manifest.json`; `RNG_PREFIX` names them for the service.

More: the [recipe](../../recipes/assortment_planning.md).

**Who needs a licence:** a Desk user for each person who plans, approves or follows the changes. A store reads its notice as an e-mail and needs none.

**The customer sets, in this order:**

1. Give the merchandisers *Range planner*, the person who approves *Range approver*, and the buyers *Range reader*. One person may hold the first two and approve a change of their own. To stop that, untick *Allow Self Approval* on the workflow's *Approve* and *Reject*.
2. Put each store's e-mail address in **Email** on its Warehouse record. iVendNext hides that field; the app shows it. A store with none gets no e-mail; its notice still stands in Desk.
3. Make the store clusters.
4. Write down what the stores already sell: a range change with **Starting range** ticked. It starts no level, stops none and tells no store.
5. Decide how the stores order. *Replenishment*, in *Retail AI Agents*, drafts each store's order every morning from its reorder levels; it uses the retailer's own AI provider's account. Without it, press **Draft the order** on a store's notice, or order as today.
6. In System Settings, set **Max File Size (MB)** to 500. Before every update iVendNext writes all the app's records to one file, and past this limit (25 MB unless it is set) the update stops. The stores' notices are the most of it: one line for each store and size of a change. The app deletes the notices of a change 400 days after its approval, once it is finished.

What the app's role may do, and no more:

- on the record types the app adds, read and write; create changes, lines and notices; delete range lines and notices (`permissions` in `manifest.json`);
- from `role_rights`, read Warehouse, Item Group, Bin, Purchase Order, Stock Settings, System Settings and Retail AI Agents; read, report on and write Item, to write its reorder rows; read and create Material Request; run *Reorder Levels by Store*; read and write *Item Variant Settings*.

That last right is for one thing. Many sites copy a style's reorder levels onto its sizes each time the style is saved, which would undo the level of each size. The report's own writer takes that copying off the first time it writes a size's level, and it can only do so for a user who may change that setting.

It opens no customer, supplier, price or sale record. Sales figures come from the report; of an order it reads the number, the item and the store. It submits nothing, and keeps nothing between passes.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s94_assortment_planning/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s94_assortment_planning/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Make a cluster of two stores that sell an item, and press **Read sales**.
- Make a range change. Press **+** beside *Range change line* and add a new item, the cluster, and the item it is like. Press **Send for approval**, and read *Line by line*.
- With *Range approver*, open the change and press **Actions**, **Approve**. Within five minutes each store has its notice, and *How far it is* says when the levels start.
- Take the similar item out with a second change, and have it approved. Once its day has come, run *Reorder Levels by Store* for that store with **Show** set to *All*: the line reads *Not ordered at this store since* that day, and **Use these levels** leaves it alone.

## What it does not do

- It works out no quantity and submits no request.
- It plans a style whole, never one color or one size.
- It does not buy for a warehouse that fills the stores: the change says which warehouse has none of a new item.
- It refuses nothing at the till. An item outside a store's range can still be sold there.
- Lines are added one by one, or loaded from a file. Data Import opens for a System Manager; give that person *Range planner* too.
- A size or a color made after a change was approved gets no level by itself. Add its style again: only the new ones start.

## Make it your own

The app's prefix is a setting (`RNG_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. To move a retailer's plan from one app to another, use `tools/deploy/copy_records.py`.

## Versions

### 0.1.0

- First version in the kit: store clusters, range changes with one approval, and the hand-over to reorder levels.
