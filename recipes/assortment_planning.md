# Assortment planning

Plan which items each store sells, and let the ordering follow. Sample: [S94](../samples/s94_assortment_planning/README.md).

A chain's range is one list: which store may order which item, and from when to when. iVendNext orders from reorder levels, one row for each item and store. This recipe keeps the list, has it approved, and writes the rows on the right day. It needs release 27.1.0.

**Who needs a licence** for *Assortment planning*: the app itself needs none. Its people: a Desk user for each person who plans, approves or follows the changes. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Keep the plan by cluster, with a line of a store's own where it differs. A plan with a line for each store and item is one that nobody can read.
2. Let only an approved change write the plan. A plan edited by hand moves, and the ordering does not.
3. Work the change out before it is approved, and show the approver the same figures that will be written.
4. Read each new item's level from the retailer's report, for a similar item. Work out none.
5. On its day, check each item and store against the plan as it stands now, then write. Two changes can be about one item.
6. Read the rows back. Mark as done only what you read.
7. Give the planner one page: the clusters across the top, last season's sales beside each choice.

<a id="the-page"></a>
## The page

*Range plan* is a page placed on Desk ([A partner page](partner_page.md)). It is a row in the *Retail* menu, and **Open the range plan** on a *Store cluster* or a *Range change* opens it there. Approvers and readers have a page of their own that changes nothing. Two pages, each with its roles, let iVendNext decide who may plan: the service never has to ask which roles a person holds.

![Range plan: a category, three clusters, and a change being made](../samples/s94_assortment_planning/screenshots/03_range_plan.png)

The code is `service/page.py`, `service/page.js` and `grid.py`. An entry of point `page` in `extension_subscriptions` places it, and `planning_screens` names it on *Planning* ([Build a planning tool](planning_tool.md)).

**What to copy for a grid of your own:**

- **Keep what you read, one record for each store.** The report takes a second or more a store, and one page may need hundreds. A *Range reading* holds a store's figures for one item group and one set of dates, zipped in a Long Text. The page opens at once from the last readings and reads them again once a day, or on **Read again**.
- **Let the page ask for the reading in pieces.** One call reads stores for 18 seconds and says how many are done; the page asks until all are. The hosting's load balancer closes a call after 60 seconds, and a page that is closed loses nothing.
- **Save every press at once,** as a line of a record in Desk (here, a *Range change* in *Draft*). Nothing has to be kept in the browser.
- **Send back what the page showed.** Each press carries how the cell stood when the page drew it. If another planner's change or an approval altered it since, the service writes nothing for that cell and answers how it stands now. The planner sees it and decides.
- **Keep to the person's stores yourself.** Your service signs in as the app's own user, so iVendNext's user permissions do not apply to what it reads. Read *User Permission* for the person in the signed context at every call, rows for *Warehouse* and for *Company*. Read them as iVendNext does: a group, or a parent company, stands for all under it unless *Hide Descendants* is ticked, and a row with *Applicable For* counts for that record type alone. Keep to them for what a call **names** too: a person kept to one store must not read, change or send a draft about another.
- **Save one press after the other.** Two quick presses on a page with no draft yet would each make one.
- **Keep the figures packed until you add them up.** 300 stores of 6,000 items took 521 MB opened at once, and 46 MB one store at a time.
- **Say nothing of what was not read.** While a store's sales are missing, the page says so, and suggests no plan.
- **Draw only the rows in sight.** 2,000 items by five clusters scroll smoothly (17 ms a frame on our laptop) when some 20 rows are in the page and the rest is empty height.
- **Zip a large answer.** A function behind the load balancer may answer with 1 MB at most.
- **Never guess a date in a paste.** *03/04/2027* is two dates. Name the row and leave it out.

**What needs a look** counts, for the category on the screen: items new to a cluster with no sales there and no similar item; items ordered in stores whose range does not have them; items in range that sold nothing; items that ran out; what leaves this month, with what is in stock and on order; a size or a color made since its style was planned; and stores that changed cluster.

**Start from what sold** suggests an item for a cluster if at least half of its stores sold it. *Make this the range* writes that down as a *Starting range*. It changes nothing in the ordering, so an item left out keeps the levels it has until somebody stops it.

<a id="the-clusters"></a>
## The clusters

A *store cluster* is a name and a list of stores, made by hand. Chains use few, and set them by category, so a cluster may name an item group. **Read sales** shows each store's sales of that group as a week's sales. Each item counts from the day the store first had it, so a store open three weeks stands fairly beside one open for years. (The report gives no figure a day for an item in its first weeks at a store, or for one that is no longer ordered: divide what it sold by the days yourself, as `rng.a_day` does.)

When a store is added to a cluster or taken out, the service drafts a change for that store: what joins its range and what leaves, with the similar item and the days its cluster has. Nothing happens to its ordering until that change is approved.

<a id="a-change"></a>
## A change

A line says *Add* or *Take out*, an item, and a cluster or one store. A style stands for all its sizes.

| The day | What it means | Left blank |
|---|---|---|
| *In range from* | the first day the item is on the shelf | today |
| *Stop ordering on* | its reorder level goes to 0 that day, and stays there | on *Take out*: today. On *Add*: never. With a last day given, on either: one order's worth of days and the lead time before it |
| *Last day* | the day it must be off the shelf | it sells until it is gone |

**A level starts early.** It is written the lead time and two days before *In range from*: one day for the morning's draft and one for the buyer to send it. The lead time is the item's own, or the site's usual one; goods moved from a warehouse take the usual one. If that day has passed, the level is written at once.

**Where a new item's level comes from.** For each store, the first of these that gives a figure:

1. The store orders the item already: nothing changes.
2. What *Reorder Levels by Store* works out for the similar item at that store, over the dates on the change. A size and color takes the same size and color.
3. The lowest of those figures among the cluster's other stores, level and quantity from the same store.
4. The item's own sales, for an item that returns.
5. None. The change then says *no starting level*, and that nothing will be ordered there.

**A new season's color is rarely last season's.** Where the similar item was never made in the new color, the same size of its color that sold most in the cluster gives the figure, and the change says so.

**For a season, name last year's dates** on the change. A boot planned in July then starts from the winter's sales.

**What the change says before it is approved:** for each line the stores, the levels and the day; the items with no starting level; stores that are filled from a warehouse which has none of the item; and for an item that leaves, what is in stock and the open requests and orders that hold it. The app cancels no order. Where a returning item still has some stock at a store, it says that *Reorder Levels by Store* will offer to lower the new level until the item sells again. It also says what turns a level into an order on this site: *Replenishment*, the site's own daily requests, or a person.

**A change can be taken back** while it waits, and canceled until its first level starts or its first ordering stops. After that, make a new change.

**The steps are the retailer's to change.** The service acts on an approved change by a mark that the workflow writes (`decided`), never by the state's name. So a retailer can add *Finance checked* before *Approved*, or a state after it, and nothing is lost ([Approvals by workflow](approvals.md#your-app-must-still-work-after-the-change)). A state added after *Approved* needs the same *Update Field* and *Update Value* as *Approved*.

<a id="the-range"></a>
## The range

One *Range line* for an item and a cluster, or an item and one store. The store's own line wins over its cluster's, and a store in two clusters has an item that either of them has. The list exports as any Desk list does.

<a id="the-notice"></a>
## The notice

Each store gets a *Store range notice* for a change, by e-mail at the address on its Warehouse record. iVendNext hides that field (`email_id`), so the manifest shows it with a property setter. Over 1,000 lines the notice comes in parts, and the e-mail goes with the first. Send it to a field of the record, never to a role: a role reaches every store.

Each line keeps the reorder row as it stood before, and what was done:

| What was done | Meaning |
|---|---|
| *Started*, *Stopped* | read back from the item |
| *Already ordered* | the store had a level of its own, which stands |
| *No level* | nothing to start from: a buyer sets one by hand |
| *Not needed* | a later change decided otherwise |
| *Not started*, *Not stopped* | iVendNext did not write it, and *Why* says so. It is tried again every day for 14 days |

**Draft the order** asks iVendNext for the store's draft request (`replenishment_draft`). It drafts everything the store's levels call for today, not this change's items alone, and submits nothing. While a draft to buy is open for the store it makes no second one, and says which to submit or delete. Goods that come by transfer are drafted once a day.

## Write a reorder level the report's way

Never write *Item Reorder* rows through the record API. A style's rows, its sizes' rows and a site's setting to copy one onto the other meet there. Call `set_reorder_levels` instead:

```
POST /api/method/ivendnext_mpos.api.v1.set_reorder_levels
  {"rows": [{"item_code": "TR2-9", "store": "Oak Street - HL", "level_new": 1, "qty_new": 4, "max_new": 0,
             "not_ordered_from": null, "level_now": null, "qty_now": null}]}
→ {"message": {"rows": [{"item_code": "TR2-9", "store": "Oak Street - HL", "written": true, "why": null}], "note": null}}
```

What to know about the call:

- **At most 200 items a call,** with all their stores. An item is one save, so send its stores together. 1,800 rows of 450 items took 11 seconds, with the checks and the reading back.
- **Send what you last read** (`level_now`, `qty_now`). A row that somebody changed since is refused, and you can look again. Leave them out and it is written over.
- **To stop an item at a store,** send the level and quantity as 0 with `not_ordered_from`, the day. A row at 0 alone is not enough: the item still sells, so the report proposes a level, and one press brings it back.
- **Stop the style after its sizes.** Once the style's row is written, a size with no row of its own reads it, and what you last read is no longer true.
- **Send the store's maximum** with a level that starts again, or 0 to take it away. An old maximum cuts a transfer.
- **Two rows at one store** (one to buy, one to move) are refused. Never call that pair stopped.
- **The role needs** Read and Write on Item, and Read on Warehouse. Give it Read and Write on *Item Variant Settings* too: on a site that copies a style's levels to its sizes, the first level written on a size takes that copying off. Without the right, the next save of a style wipes the levels of its sizes.

## Read the report for one store

`run_report` on *Reorder Levels by Store*, with `store`, `from_date`, `to_date` and `"show": ["All"]`. The role needs the report, Read and Report on Item, and Read on Warehouse. Two things the columns do not show:

- A line for an item that is no longer ordered (stopped, disabled or past its end of life) has no `level_new`. It has `level_from_sales` and `qty_from_sales`: what its sales would call for.
- `first_here` is the day an item new to the store came in, and `ran_out` says that its shelf was empty in those dates.

**The time follows the store, not the item group.** At one store with 50,000 items and 700,000 stock movements, 90 days took 8 seconds and 182 days 14. An item group made the answer smaller, and hardly faster (13 seconds for the 182 days). Three stores at once took 17 seconds and six took 40, so read three at a time.

## Limits

- A change is worked out in one go: some 13 minutes, and at most 150,000 pairs of a store and a size. Send a larger one for fewer clusters at a time.
- A size or a color made after a change was approved gets no level by itself. The page names it; add its style again, and only the new ones start.
- A site refuses to make two records of one type at the same moment now and then (`QueryDeadlockError`, HTTP 500). It has undone the whole call, so send it again.
- A store that is renamed reads as one that joined: a change is drafted for it. Delete the draft's lines, then the draft.

## Make it your own

The prefix is a setting (`RNG_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually changes where a new item's level comes from, or adds a second approval above a number of stores.
