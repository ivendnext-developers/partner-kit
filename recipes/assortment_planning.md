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
7. Draft a first order as requests that a person submits, and start the item's reorder level only when the goods have arrived ([A first order](#a-first-order)).
8. Give the planner one page: the clusters across the top, last season's sales beside each choice.

<a id="the-page"></a>
## The page

*Range plan* is a page placed on Desk ([A partner page](partner_page.md)). It stands on the *Planning* page (`planning_screens` in the manifest), and **Open the range plan** on a *Store cluster* or a *Range change* opens it there. Approvers and readers have a page of their own that changes nothing. Two pages, each with its roles, let iVendNext decide who may plan: the service never has to ask which roles a person holds.

![Range plan: a category, three clusters, and a change being made](../samples/s94_assortment_planning/screenshots/03_range_plan.png)

The code is `service/page.py`, `service/page.js` and `grid.py`; for the view *Buy*, `service/buyview.py` and `service/buy.js`. An entry of point `page` in `extension_subscriptions` places it, and `planning_screens` names it on *Planning* ([Build a planning tool](planning_tool.md)).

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
- **Let the site add up what a filter needs.** The page filters by any color, size or other attribute. One read, grouped by style, attribute and value, gives the values of 6,000 styles with 84,000 sizes in 3 seconds. It is made once for an item group, while the page is in use already.
- **Zip a large answer.** A function behind the load balancer may answer with 1 MB at most.
- **Never guess a date in a paste.** *03/04/2027* is two dates. Name the row and leave it out.

**The view *Buy*** is where a planner types the first orders of a change: a row for each item that joins the cluster, a box for the quantity, and beside it what each size gets, the weeks of sales it comes to and what to look at. **What to copy for a page that shows a sum before it is sent:**

- **Call the code that sends it.** The view opens the lines into the same plan, with the same first orders (`rng.Plan`, `buy.First`), and saves nothing. So what a planner reads on the line is what the approver reads.
- **Work out together only what meets.** Two lines of a change touch each other where they are about one item: a store in two clusters, or a warehouse's stock. So one press works out one item's lines, in a quarter of a second, and never the whole change.
- **Show the rows first and their figures after,** some forty items a call. 600 lines open in 0.2 seconds, and the last figures stand 9 seconds later. The planner types meanwhile.
- **Leave out an answer that is older than what was saved.** Figures asked for before a press may come back after it. Each carries the line's `modified`.
- **Keep the report's lines by size** beside the figures by style (`grid.by_size`), so nothing is read again from the report when a quantity is typed.
- **Tell a clearance apart in a rate.** A sandal that sold 1,200 in six months sold 300 of them in August at half price. *Six weeks of sales* at that rate buys too many. `buy.cleared` takes the item's sales by day and price, added up by the site; the full price is that of the dearest tenth it sold; a day on which most went at 70% of it or less is left out, and so is a quiet day after it. Say which days you left out, beside the rate.
- **Say the budget's sentence before the send, with the send's own words** (`page_beside`, `otb.against`). The page hands back what the split said would be bought, by item group and month, and the answer is what the change will read. A month with no budget is said too.
- **Turn weeks into pieces, and keep the pieces.** The planner types 6, the line holds 22 a store, and *About 6 weeks of sales* stands under it. Two colors that start like one item share its customers: each gets half.

**What needs a look** counts, for the category on the screen: items new to a cluster with no sales there and no similar item; items ordered in stores whose range does not have them; items in range that sold nothing; items that ran out; what leaves this month, with what is in stock and on order; a size or a color made since its style was planned; and stores that changed cluster.

**Start from what sold** suggests an item for a cluster if at least half of its stores sold it. *Make this the range and send it for approval* writes that down as a *Starting range*, from today. It changes nothing in the ordering, so an item left out keeps the levels it has until somebody stops it. **For a season still to come** the planner gives its first and last day beside the suggestion: the same cells are then ordinary lines of the change she is making, their levels start and stop for those days, and nothing is sent until she sends it. A button that sends says so.

**Before it is sent, she reads what her approver will read.** *Send for approval* first works the change out with nothing written: what needs a look, what it buys beside the budget, and the first orders, with a box for a word to the approver. Let one function do both (`reckoned` in `service/app.py`), so that the two never differ, and give it the sales the page has read already: 0.5 seconds here, where the reports took ten.

**A style is planned whole, or color by color, in one place.** Both together is one shoe on two lines. When somebody adds a style that has lines for its colors there, leave them as they are and say so, also where the colors are in a colleague's change.

<a id="the-clusters"></a>
## The clusters

A *store cluster* is a name and a list of stores, made by hand. Chains use few, and set them by category, so a cluster may name an item group. **Read sales** shows each store's sales of that group as a week's sales. Each item counts from the day the store first had it, so a store open three weeks stands fairly beside one open for years. Work the week out from what sold and the days, as `rng.over_days` does, and not from the report's `a_day`: from release 27.1.0 that figure says what will sell from the last day on, 0 for an item whose season is over by then. To size a buy in weeks of sales, count the days the store had the item where it was without it for a third of the days or more (`days_in_stock`; `rng.pace`), but not beside a rate that leaves a clearance out: that rate leaves out the empty days after it already. To share out a delivery, `a_day` is the right figure (`rng.a_day`).

When a store is added to a cluster or taken out, the service drafts a change for that store: what joins its range and what leaves, with the similar item and the days its cluster has. Nothing happens to its ordering until that change is approved.

*Most options* on a cluster is how many options its planner wants in the range at most. A style planned whole is one option; planned color by color, each color is one. The page's heading and the approver read the count on the day the last item of the change has joined (*42 options on 1 Mar 2027, 2 over the 40 set for it*). It is said, and nothing is refused.

<a id="a-change"></a>
## A change

A line says *Add* or *Take out*, an item, and a cluster or one store. A style stands for all its sizes, or for those of one color where the line names one. In one place, a color's own line wins over its style's; a style taken out whole takes its colors' lines with it.

A third choice, *Follow its cluster*, is for one store. It takes the store's own line away, and what its cluster has for the item counts there again: it joins, or it stops. **Follow its cluster again**, on the page under *One store*, writes that line. A canceled change gives the store's line back.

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

<a id="a-first-order"></a>
## A first order

A new item's starting level orders a few pieces at a time. A buyer who launches a style wants a chosen quantity in each store on the first day, in the right sizes. That is a **first order**: a typed quantity, on a line that adds an item.

| On the line | What it does |
|---|---|
| *Color* | one color of the style. A style made in several colors takes a first order color by color |
| *First order* | *The same for each store*; *By share*: a total for the cluster ([below](#a-total-shared)); or *None*: then the starting level orders it, as before |
| *A store gets* | the quantity for each store, in all sizes together; or how many packs |
| *In packs* | every store gets whole packs, each with the same sizes. *Units in a pack* is shared by the size curve |
| *Size by size* | the sizes typed by hand, as *7: 1, 8: 2, 9: 3*: what the supplier's pack holds or, without packs, what each store gets |
| *Filled from* | the warehouse that sends it. Left blank: the item's default warehouse. A store that buys direct needs none |
| *And for the warehouse* | bought beyond what the stores are sent, so that their first reorders find stock |
| *Size curve* | how the sizes share it. Left blank: made from what the similar item sold in these stores, or the item itself where none is named. A style with no sizes needs none |
| *Start a reorder level too* | *No* for a one-off buy. *Start reorder levels for these items* on the change sets it for every line that does not say |

**The code is `buy.py`** (the sums and the words, no network), `share.py` (a total shared) and `service/orders.py` (the requests).

**What to copy:**

- **Split across the stores together, not store by store.** 24 pairs with 6% in size 7 is 1.44 pairs. Rounded in each of 22 stores alike, size 7 gets 22 pairs where the curve calls for 32. `deal` hands the units out one at a time, each to the size furthest behind its share of everything handed out so far. Every store gets exactly its quantity, and each size's total comes within about one unit.
- **Say what a pack costs in fit.** A pack is the same for every store, so its rounding is repeated in each: two packs of 12 give 22 stores 44 pairs of size 7 where the curve calls for 32. The view shows both numbers.
- **Freeze the figures when the change is sent.** They stand on each store's notice, the approver reads them, and those very figures are drafted.
- **Never let two things order the same goods.** An item with a first order gets its reorder level only once the goods have arrived. Stock left from last season does not start it, and nor does a draft that a buyer deleted. For a first order that will not come, a person presses **Start the levels now**. The same holds between two changes: while one has a first order under way for a store and a size, another drafts none there and leaves the level to it.
- **Look at the range again before you draft.** A line may have been deleted, or the item taken out, since the change was sent.
- **Draft, and never submit.** The app's user has no right to submit a request.

**What is drafted, once the change is approved:** for each store one request to buy, and one for each warehouse it is sent from, at most 500 lines each; for each warehouse one request to buy what it must send, less what it has and has coming, not counting what it has promised to other requests. A quantity to buy is raised to the item's least order and rounded up to whole buying units. [How to draft a request](stock_alerts.md#draft-a-purchase-request).

**What became of it** is read once a day, and again by the pass after somebody has moved it, and stands on the store's notice: *Submitted*, *Ordered 24*, *Arrived 18 of 24*, *Closed with 6 not delivered*, *Deleted*. Three things to know when you read it yourself:

- **Closing a purchase order leaves the request as it was.** Read the order's own state, through the order lines that name the request's line (`material_request_item`).
- **A transfer never writes what was received on the request.** The line's `ordered_qty` says what was sent. While the request's `transfer_status` reads *In Transit*, look in the stock ledger for what came in at the store.
- **A request that is canceled and amended has a new number.** Find it by `amended_from`.

**Read a record again when a person has moved it.** No service runs when a record is opened, and a figure that is read once a day tells a buyer to submit what she submitted ten minutes ago. Each pass asks for the requests that name one of your records and were saved in the last quarter of an hour (`modified`), and reads those records again: `touched` in `service/retailer.py`, one small read. A request that was deleted leaves nothing to find, so keep the day's own look. Say beside the figure when it was read.

**A change canceled** before its first goods arrive takes its drafts with it. Requests already submitted are named for the buyer.

<a id="a-total-shared"></a>
### A total shared

A fashion buyer often starts from the other end: 480 pairs for eight stores, more where more is sold, none with too few to fill a shelf, and some kept back until it is clear where the shoe sells.

| On the line | What it does |
|---|---|
| *Total for the cluster* | in all stores and sizes together, with the part held back |
| *Share by* | *This category's weekly sales*, or *The similar item's weekly sales* |
| *Least a store*, *Most a store* | no store gets fewer or more |
| *Held back, %* | bought, and kept at the warehouse that fills these stores |
| *Share rule* | fills in the four above, once. Type over any of them |

**The sum is `share.out`.** Each store gets its weight's share, held to the least and the most, and all the stores in between get the same multiple of their weight. Do not fix the stores over and under in one step and share the rest: that can push another store over. Find the one multiple that makes the total come out. By hand, for 288 pairs, 18 to 48 a store:

| Store | A week's sales | By sales alone | Gets |
|---|---|---|---|
| Harbour Mall | 62 | 63.8 | **48** |
| Pier 9 | 48 | 49.4 | **48** |
| Union Square | 44 | 45.3 | **48** |
| Riverside | 36 | 37.0 | **40** |
| Northgate | 30 | 30.9 | **33** |
| Old Town | 26 | 26.7 | **29** |
| Station Hall | 22 | 22.6 | **24** |
| Airport | 12 | 12.3 | **18** |

The multiple is 1.105: 44 × 1.105 is 48.6, so *Union Square* is held to the most too.

**What to copy:**

- **Say what the rule cannot do.** *8 stores with a least of 18 need 144, more than the 120 being sent. Lower the least, send more, or hold back less.* The change is not sent until that line is mended. *96 could not be placed: every store is at its most of 48* is said too, with the total that avoids it.
- **Copy a rule's figures onto the line, and freeze them there.** A rule somebody changes in March must not change a buy approved in February. `rule_filled` keeps what the rule gave, so a figure typed over it stands, a nought too.
- **Share first, then leave out.** A store that orders the item already gets no first order, and the others get what they would have had.
- **Give the sum what each store has, when the goods go out later.** `share.out(…, has=…)` shares what is sent and what the stores hold together, and asks no store to send any back.

An item that is bought in cases, with no sizes, is shared in whole cases where a store buys direct. Where a warehouse sends it, in single units.

<a id="a-share-rule"></a>
### A share rule

A name and the four figures: *Launch*: this category's weekly sales, 18 to 48 a store, 40% held back. Planners make as many as they use, under *Share rule*. None is needed: a line can carry its own figures, and a total with no figures at all is shared by sales alone.

<a id="send-to-stores"></a>
## Send goods out to stores

Goods arrive at the warehouse, or sit there held back from a first buy, and somebody decides how many each store gets. The page *Send to stores* does it in four steps: pick the receipt, look at the split, correct it, send it. The code is `send.py` (the sums and the words) and `service/deliveries.py` (the page's calls and the pass). The split is `share.out`, the same sum as [a total shared](#a-total-shared), with what each store has.

**The pool is what is sent and what the stores have, together.** Each store should end with its weight's part of it, never with less than it has, never under the least or over the most. By hand, for 42 pairs of size 10, 1 to 12 a store:

| Store | A week's sales | Has or has coming | Ends with | Gets |
|---|---|---|---|---|
| Harbour Mall | 62 | 2 | 12 | **10** |
| Pier 9 | 48 | 0 | 12 | **12** |
| Union Square | 44 | 5 | 11.70 | **7** |
| Riverside | 36 | 4 | 9.57 | **5** |
| Northgate | 30 | 6 | 7.97 | **2** |
| Old Town | 26 | 3 | 6.91 | **4** |
| Station Hall | 22 | 4 | 5.85 | **2** |
| Airport | 12 | 4 | 4 | **0** |

The pool is 42 + 28 = 70, and the multiple of the weights is 0.2658. A plain share of the 42 would send *Airport* 1.8 more pairs of a size it has not sold down.

**What to copy:**

- **Take off what is promised.** What a warehouse can send is what it holds, less what it keeps for customers' orders, less what open transfer requests still ask it for, less your own drafts that nobody has submitted. A draft transfer holds no stock, and a request holds none at the warehouse it asks.
- **Count the same goods at the store.** On order, asked for, in a draft, and **on their way through another warehouse**. For those last, no stock record of the store says anything: read the submitted entries with `add_to_transit` 1 and `per_transferred` below 100, and count `transfer_qty` less `transferred_qty`.
- **Let the transfer say its store twice.** When a clerk ticks **Add to Transit** on a draft, Desk empties the store on every line and puts the warehouse on the way there; the entry that receives the goods comes up with no store. A read-only field of your own, *For store*, stays on the draft and is copied to that entry. Leave `no_copy` off it. Put `no_copy` on the field that names your record, or the receiving entry counts as a second transfer.
- **Read the stock again when you draft,** the warehouse's, the stores' and what the receipt has left: somebody may have made the split two days ago. Where fewer are there than the stores were to get, share what is there again and say who gets fewer. Hold nothing up.
- **Count what you have given and not drafted yet.** A press cut off after three of eight transfers, or one transfer the site refused, leaves goods promised that no draft shows (`undrafted` in `service/retailer.py`).
- **Draft one store at a time, and look for a draft before you make it.** The press and a pass can both be at it: a time written on the record with its `modified` lets one of the two in, and the site refuses the other.
- **Say who gets nothing before it is sent, and why.** After it, a list of nine transfers does not name the four stores that have none. The sums are one read, grouped by store. So are the items the stores range and the warehouse has none of: they stand in no list of goods.
- **Keep the day the rest goes out** where the rest is, and tell people on that day: a notification *Days After* the date, 0 days, mails the planners and the buyers; the page says it at its top until the goods are sent. Refuse a day that has gone by: in January somebody types last year's, and nobody is ever told.
- **A person's figure stands.** Typed over, it stays when the item is shared again, and the others share what it leaves. A store's own maximum (`custom_mpos_max_stock_level` on its reorder row) is checked by iVendNext on a transfer request, never on a transfer made directly: check it yourself.

A receipt's lines are read through the receipt; `stock_qty` is what was accepted, `received_qty` counts the rejects too. A store is listed for an item when the item is in its range and its ordering has not stopped. It is ticked when this warehouse is the item's usual one (its default warehouse), or the item has none, and the item joins the store's range within the usual delivery time.

200 items for 22 stores were split in 2 seconds and drafted in 10, 22 transfers of 200 lines. A draft of 500 lines takes about 2 seconds.

**The workflow** is *Draft*, *Sent to the warehouse*, *Canceled*. The page takes the first step as the app's user, and a planner can take the same one under **Actions**, so the manifest has it twice, once for each role. A retailer who wants a second person to look first puts a state in between: change the *Next State* of **both** rows to it, and add its own rows on to *Sent to the warehouse* and back to *Draft*. Nothing is drafted while an allocation waits there. A **Cancel** deletes the drafts and names the transfers already submitted.

<a id="open-to-buy"></a>
## Open to buy

A buyer has a budget to buy with, by category and month, and asks each morning what is left of it. The page *Open to buy* answers from the retailer's own orders and receipts. The code is `otb.py` (the sums and the words) and `service/budgets.py` (the reads, the page's calls and the pass).

**Open is the budget, less what has arrived, less what is still to come, less what is late.** By hand, for running shoes in March, read on 3 March:

| | | |
|---|---|---|
| Budget | | 120,000 |
| Arrived | receipts booked on 1 and 2 March | 38,400 |
| Still to come | orders due in March. One of them: 300 pairs, a net amount of 16,200, 100 received: 16,200 × 200 ÷ 300 = 10,800 | 52,300 |
| Late | an order due on 20 February, not received | 6,100 |
| **Open** | | **23,200** |

A change that buys 528 pairs at 54, 28,512, passes it by 5,312, and says so before it is approved. Once 300 of the pairs are ordered, 16,200 moves from *Planned* to *Still to come*: nothing is counted twice, and nothing is lost between the request and the order.

**What to copy:**

- **An order counts in the month its goods are due** (`schedule_date` on its line), and until they arrive, whether it is billed or not. Read the lines through the order: submitted, not *Closed*, `per_received` below 100. What is left of a line is its `base_net_amount` times the part not received.
- **Late from the day after,** not from the end of the month: on the 26th an order due on the 15th is what the buyer is asked about. It counts in the running month either way, so nothing else moves.
- **Late counts from the first month that has a budget.** A chain has years of orders that nobody closed: list those apart, and count none of them.
- **Goods arrive in two ways:** on a purchase receipt, and on a supplier's invoice with `update_stock` 1. Read both, or open rises as goods land. A return counts as minus.
- **Leave out the return of rejected goods** (`return_qty_from_rejected_warehouse` 1 on the receipt's line). A receipt's amount never held them. The report *Purchase Analytics* takes them off, and reads too low by that much.
- **A return on an open order is owed again:** iVendNext lowers what the order has received. It frees nothing until the order is closed.
- **A buy that is not on an order yet has three places:** a change that waits for approval, a draft request, a submitted request less what is ordered of it. Read each buy in one of them (`otb_buys`).
- **A category is an item group with everything under it.** For a total, add the highest category with a budget in each branch, and nothing below it.
- **Show what can still be bought beside what is open in all.** One category bought over its budget takes from the total what another has left: with 57,081 open for sandals and four others 48,107 over, the total says 8,974. Add the open ones alone, and show both. Take off what is planned and not ordered yet, or a buy that was approved yesterday is bought twice.
- **Give the budget as one table to hand over:** categories down, months across, a sum at each end, one figure a cell. A list of records is not a sheet anybody sends.
- **Add up where the data is.** `sum(…)` with `group_by` on the item group and the day answers a year of 394,000 receipt lines in 1.2 seconds; 12,000 open order lines are read in 0.1. So the page reads everything each time it opens, and needs no night's figure to bring up to date.
- **Leave out what is no purchase of goods.** A delivery charge or a repair on an order (`is_stock_item` 0) is billed, and never waited for; the receipt made from the order carries it too. A move between the company's own warehouses can be written as an order and a receipt from itself: `represents_company` is then the company.
- **Place nothing by a guess.** A pasted block whose headings or names cannot be read is not taken by its places: a figure on the wrong category reads as well as one on the right.
- **A saved figure is for the company and the cell it was typed in,** whatever the person picks while it waits its turn. And a reading that ends while somebody types keeps the box and what is in it: taking a focused box off the page fires its change.
- **Read an amount as people type it.** 120,000 and 120000.00 and 120 000 are one figure. The last three figures after a sign are thousands, whichever sign it is. What cannot be read is left as it was, and named.

An item's buying price is for one stock unit in the company's money: from the site's buying price list, a price for a case divided by the units in it; else the item's last purchase price. A price in another currency is not used. iVendNext keeps no price for a style, only for its sizes. An item with no price is named, and not counted.

The figures on *Category budget* are written once a day, and within five minutes of a budget that somebody typed or imported in Desk. No workflow comes with it: a budget is typed by whoever holds the right, and nothing follows from it but a figure. A retailer who wants budgets approved adds a workflow to the record; the app reads a budget whatever its state.

To have an order or a request *stopped* when it passes a figure, iVendNext's own **Budget** can be kept by item group, once an *Accounting Dimension* is made for it. It counts as accounts do: an order until it is billed, never a receipt.

<a id="make-the-budget"></a>
### Make the budget

Before a season a planner works the budget out in a spreadsheet: **planned intake is planned sales, and the stock to end the month with, less the stock at its start.** The view *Make the budget* does it on the page, for each category and month, at cost. The code is `intake.py` (the sums and the words) and `service/making.py` (the reads and the page's calls).

By hand, in December, for bags that will have 2,000 in stock on 1 January with nothing on order, ten per cent more than last year, and four weeks of stock to end each month with:

| | January | February | March |
|---|---|---|---|
| Last year | 1,000 | 800 | 1,200 |
| Planned sales | 1,100 | 880 | 1,320 |
| Stock to end with | the 28 days of February: 880 | 28 of March's 31 days: 1,192 | April, not planned yet, sold none a year ago: 0 |
| Less the stock at the start | 2,000 | 900 | 1,192 |
| **Planned intake** | below nothing, so **0**; 900 is left | **1,172** | **128** |

**What to copy:**

- **What sales cost, from the site's own stock ledger.** `sum(stock_value_difference)` on *Stock Ledger Entry*, for the vouchers *Sales Invoice* and *Delivery Note*, with `is_cancelled` 0: what left the stock, on the day it left, with returns taken off. A till's day becomes such an invoice when it is closed. It needs no right on a sale, and no customer or selling price is read. *Gross Profit* gives the same figures, but dates goods sent on a delivery note by their invoice.
- **A field of the record a link names, in one read:** `item_code.item_group as category`, with `category` in `group_by`; and `warehouse.company` as a filter on *Bin*.
- **The stock on the first of the month** is what the shelves are worth now (`sum(stock_value)` on *Bin*) less what the ledger says moved since. *Stock Balance* gives the same.
- **Keep the day's reading.** The ledger has no index by day, so each read passes over all of it: thirteen months of 3 million lines take 9 seconds in one read, 6 in three side by side. The app keeps the answer for the day in a small record of its own, and a typed figure then answers in 0.1.
- **The month a chain began in is no last year,** unless it sold from the first week: half a month would plan half a month. The page says from which month last year answers. Read one month more than a year to know.
- **A site keeps an empty number as 0.** *Nothing is planned to sell* and *nobody has planned it* look the same there: say which 0 a person typed in a field of its own (`plan_typed`), and mark a row that has no budget yet, or a plan reads as a budget of nothing.
- **An offer must not move as it is taken.** A month starts with what the plan of the month before ends with, not with what its budget would bring: else using January's figure changes February's under the planner's hand. An order that is already larger than the plan does count.
- **The running month is no plan.** It starts with what the shelves held, and what comes in is what arrived and is ordered, with what is still open of its budget. For a department with no budget of its own, add what is open in the budgets under it, or it ends its month with less than its categories do. Count an order that is a month or two overdue even where no budget began yet: the goods are still coming, and a planner who is not told buys them again.
- **Let a month nobody has planned grow as the last planned one does, and say so.** Eight weeks after July run into August and September. With July planned 8% up they count last year's sales 8% up, not bare: *August 2027 and September 2027 are not planned yet: they count as last year's, 8% up, as July 2027 is planned.* A month planned at more than half as much again as its last year says nothing of the next, and neither does one out of season.
- **Say a sum only when all of it is known.** While one category has no planned intake yet, a total of the others reads as *nothing to buy* for it.
- **Set what the person read.** The button sends the figures on the screen, not *work it out and save it*. A figure typed a moment before is worked in first, and budgets that are there already are asked about.
- **Keep the first budget** as it stood at the end of the day it was given: a slip put right the same day is not what anybody promised.

<a id="by-week"></a>
### By week

On a Monday a planner is asked why one store is behind, and which department it is. The view *By week* sets each category's last week beside the same week last year and beside its plan; a press on a category lists its stores, and a press on a store lists its categories. It is on *Planning* as a page of its own as well, *Last week*, for all three roles: in a planner's walk nobody looked for last week's sales under *Open to buy*. The code is `week.py` (the sums and the words), `service/trading.py` (the reads, the page's calls and the pass) and `service/week.js`.

![By week: last week by category, and one category week by week](../samples/s94_assortment_planning/screenshots/15_by_week.png)

**What the plan asks of one store** is that store's own last year, moved as the plan moves the category's. By hand, for shoes in one week: the chain's sales cost 640 a year ago and 700 is planned, so the plan asks for 700 ÷ 640 of last year, 1.094. A store that opened since made 300 of this year's 1,700 in sales, and that part of the plan is its own: 1.094 × 1,400 ÷ 1,700 = 0.901 is asked of the others. A store that sold 1,200 a year ago is asked for 1,081; it sold 900, and is 181 behind.

**What to copy:**

- **Read sales as sums.** `sum(base_net_amount)` and `sum(stock_qty)` on the lines of *POS Invoice* and of *Sales Invoice*, grouped by item group and day. Of the first, leave out the modes *Order*, *Delivery* and *Quotation*; of the second, those with `is_consolidated` 1, which a till's day close made, and opening invoices. [*Sales vs last year*](sales_vs_last_year.md) and [*Daily flash report*](daily_flash.md) count the same. No sale, customer or cashier is read.
- **The same week last year is 52 weeks back,** so a Saturday stands beside a Saturday. Start the week on the site's own day: `first_day_of_the_week` in *System Settings*, Sunday where nobody set it.
- **Leave a new store's part of the plan with the new store.** Growth planned for a store that opened in spring, asked of every store, makes each of the old ones read as behind.
- **Compare the same stores.** A store counts in a week where it sold in that week both years. One that opened since is shown and not compared, or the chain looks better than its stores are.
- **Keep money at one measure in a sum.** A plan, a cost and a stock are at cost, and sales at selling price: set the plan beside the cost of what was sold, and say on each column which it is.
- **Give each week the part of the month's plan that it had of last year's sales.** Spread evenly, December's plan asks too little of the week before Christmas and too much of the first, and every store reads as ahead or behind for no reason of its own. With no last year, each day has the same.
- **The stock at the end of a week that is over** is what the shelves are worth now, less what the ledger says moved since that day.
- **Keep what is read each day, and work out the rest when asked.** Two years of 1.2 million till lines and thirteen months of 3 million ledger lines take 10 seconds together: once a day, on one small record. The stores of a week are 0.6 seconds: read then, and never kept. 300 stores by 10 categories by 78 weeks would be 234,000 records.
- **Go on to the shoe.** *Which department* is half an answer: the next question is which style, and which size is out. For one store and one category that is a read of its tills' lines by item, this year and last, and its stock records (`styles_at`): a tenth of a second. Sort by what was lost on last year, name the sizes there are none left of, and add the two sums up to the line the person came from.
- **Carry a pace, not a rate.** On the day after Christmas four weeks' average says that boots run out in February; last year's own weeks say that a third of them is left. Each week to come sells what it sold last year, times the last four weeks over the same four last year: *At the pace of the last 4 weeks, 25.3% below the same weeks last year, …*. Where last year sold less than a quarter of that in those four weeks, as in a season's first days, the pace would multiply by ten: the average stands there, and the sentence says *At the rate of*. Add what is ordered to come by the last day and what is overdue, and name the month that has no budget.
- **Give a table that people take to a meeting one figure a cell when it is copied.** On the page two figures stand in a cell, and each would land on a line of its own. A `copy` listener on the table writes the rows as tab-separated text; a button does the same through a selected text box and `document.execCommand("copy")`, since a page in a frame may not write to the clipboard by itself.

**Stock turn** is the cost of a year's sales, divided by the average of the stock at its week ends. A chain that has sold for less than a year is brought to a year, and the record says over how many weeks. **ABC classes** sort the items of a category by sales value, the largest first: an item is A while those before it make less than 80% of the sales, B while they make less than 95%, then C. Both are Report Builder reports over records the app writes, since such a report neither adds nor divides. **Such a report says nothing of what it does not hold,** either: the classes are of the categories somebody has read, so the app marks one line of each other category *Not read yet*, and those stand first. It sorts by one field, so the app writes a place for it: the category, then what sold most.

<a id="a-size-curve"></a>
### A size curve

A size's share is what it sold, over what all the sizes sold: the similar item, in the cluster's stores, over the dates on the change. A size that sold out counts for more than it sold (below). Size means every attribute but the color, so a waist and a length together are one size. A share typed under *Yours* is kept, and the other sizes share what is left.

A size that sold none has no share, and the curve says which of two facts is true: *Received in 18 stores, sold none*, or *Never received here, so nothing is known*. Read the first from the stock ledger: a stock record can stand though nothing ever arrived.

**A size that sold out sold less than it could have.** The report's line says on how many of the dates' days the store had the item (`days_in_stock`). From those the curve works out how much of the time the size was in stock, and divides once: 40 sold in 78% of the time counts as 51.3. Five things to copy, each found by trying it on made-up chains whose true split was known:

- **Work out one percentage for the size, not one for each store.** Dividing store by store and adding up after looks fairer, and is worse than no correction wherever a store sells only a few of a size: one pair sold on the one day a small store had it becomes 45. Over 22 stores that sell 20 pairs each, with too few of the best size sent, the curve was 14 points wrong with nothing corrected, 19 store by store, and 6 this way.
- **Let a store count by what it sold of the style.** With every store counted alike, 18 small stores with a pair of each size outvote four flagships, and the curve was 11 points wrong where the uncorrected one was 5. Counted by sales it was 4.
- **Measure against the days the style was there, not the dates.** A style that came half way through was short of nothing, and its small sizes, which sold too few to correct, must not shrink beside the others.
- **Know when it is too few to go by.** A size with fewer than five sold is left as it is. So is every size where they sold under ten each on average. Those that were out are marked, and the planner types the share. And where one store's figures do not say the days, nothing is corrected: a half-corrected curve is wrong in a way nobody can see.
- **Stop at three times what it sold.** A launch sells most in its first weeks, so a size that was gone after two of them did not miss as many sales as the days say. With half of what is left selling every four weeks, the mended curve was 13 points wrong without a ceiling and 6 with it (15 with nothing corrected). It also keeps five sold on one day from becoming the largest size.

A store that sold none of a size, and has no reorder level for it, has no line in the report and counts as having had it, so an edge size sent to a few stores is corrected too little and never too much. Only the split is corrected: the level a new size starts from is the report's own, from what was sold. A size that was in stock on none of the days says so, where it has a reorder level in each store it came to; without one the report has no line, and it reads as *sold none*.

Each line has a curve of its own, made at the first send and read again at each send, so a share typed for one color moves no other. A share typed after the change was sent counts once the change is taken back and sent again.

Where the similar item sold too few to trust, the planner fills *Or from a whole category* on the line's curve and presses **Read the sizes**: the category's sales then give the shares.

A planner may also make a curve by hand, for one style or for a whole category, and name it on any number of lines. **Read the sizes** reads it. A share typed on the page beside a line that uses such a curve makes a copy for that line (*Copied from*): the curve it came from, and its other lines, stay as they were.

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
| *Not needed* | a later change decided otherwise, or another change's first order starts the level |
| *Not asked for* | a one-off buy: no level was wanted |
| *First order* | on a warehouse's notice: what it buys to fill the stores |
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
- **For a season, send `keep_until`,** the day the level is meant for. Without it a new level is left alone for some five weeks, and then the report may propose another. This sample does not send it yet.
- **Two rows at one store** (one to buy, one to move) are refused. Never call that pair stopped.
- **The role needs** Read and Write on Item, and Read on Warehouse. Give it Read and Write on *Item Variant Settings* too: on a site that copies a style's levels to its sizes, the first level written on a size takes that copying off. Without the right, the next save of a style wipes the levels of its sizes.

## Read the report for one store

`run_report` on *Reorder Levels by Store*, with `store`, `from_date`, `to_date` and `"show": ["All"]`. The role needs the report, Read and Report on Item, and Read on Warehouse. Three things the columns do not show:

- A line for an item that is no longer ordered (stopped, disabled or past its end of life) has no `level_new`. It has `level_from_sales` and `qty_from_sales`: what its sales would call for.
- **A line with `kept_until` has the same two names and is not stopped:** it is ordered where its level or quantity is above 0. Its level was set for a season, or started again after a stop, and the report leaves it alone until that day. Read `kept_until` before you call an item *no longer ordered*, or you write a new level over a buyer's.
- `first_here` is the day an item new to the store came in, and `ran_out` says that its shelf was empty in those dates.

**The time follows the store, not the item group.** At one store with 50,000 items and 700,000 stock movements, 90 days took 8 seconds and 182 days 14. An item group made the answer smaller, and hardly faster (13 seconds for the 182 days). Three stores at once took 17 seconds and six took 40, so read three at a time.

## Limits

- A change is worked out in one go: some 13 minutes, and at most 150,000 pairs of a store and a size. Send a larger one for fewer clusters at a time.
- A size or a color made after a change was approved gets no level by itself. The page names it; add its style again (or its color, where the color has a line of its own), and only the new ones start.
- A site refuses to make two records of one type at the same moment now and then (`QueryDeadlockError`, HTTP 500). It has undone the whole call, so send it again.
- A store that is renamed reads as one that joined: a change is drafted for it. Delete the draft's lines, then the draft.

## Make it your own

The prefix is a setting (`RNG_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually changes where a new item's level comes from, or adds a second approval above a number of stores.
