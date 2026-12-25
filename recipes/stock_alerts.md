# Stock alerts and a draft transfer request

This recipe sends an alert when a store's stock falls below its minimum, or when a batch is about to expire. It also makes the stock transfer request for it, as a **draft** that a person checks and submits. iVendNext's automatic reorder makes the request but **submits** it, and it has no expiry alert. This recipe builds **an outside app on a schedule**. The app reads the stock and writes alerts on a record type that it adds; a manifest notification announces each alert. It makes one draft request for each store and day. It is for an iVendNext developer who has made an outside app before ([the event feed recipe](event_feed.md)).

**Reference implementation:** `samples/s27_stock_alerts/` (*Stock alerts and a draft transfer request*).

**When to use it.** A person must approve each transfer, or the retailer wants expiry alerts. If a submitted request is fine and no expiry alert is needed, configure the standard reorder instead (the card *A reminder for each store when stock is below its level*): no code.

## Steps

1. **Keep the settings in iVendNext.** Keep one record of your settings type in the retailer's iVendNext, named `Default` (below). The retailer edits it in Desk; the service reads it at each run.
2. **Read records, not reports.** The store's projected stock from *Bin*; the items' reorder rows through the item (`/api/resource/Item` with the fields `reorder_levels.warehouse`, `reorder_levels.warehouse_reorder_level`, `reorder_levels.warehouse_reorder_qty`, `reorder_levels.material_request_type`, and the filter `["Item Reorder", "warehouse_reorder_level", ">", 0]`). From release 27.1.0 a buyer may also set the day from which a store orders no more of an item (*Not ordered at this store from*). This read does not look at it, so the level must be set to 0 on that day too, or the alerts go on. Read the batches from *Batch* (`expiry_date` up to today plus the days). A read joined to child rows sends no `order_by` on `name`: iVendNext refuses it as ambiguous.
3. **Ask the shop for each batch's quantity in each store**, one call for each batch you alert on: `/api/method/ivendnext_mpos.api.v1.get_batch_qty` with `batch_no` and `for_stock_levels=1`, and no item or store. It answers one row for each store that holds the batch: `warehouse` and `qty`. It counts only what the stock ledger moved. Do not add up the batch records yourself: some name a batch and move no stock, as a pick list does, or the till's invoice for a sale with something to collect later ([the table](expiry_recall.md)). A till sale counts once the books have posted it. `for_stock_levels=1` keeps expired batches in the answer. Send no item: with one, iVendNext also takes off what is reserved. Do not ask for every batch in one call: on a large site it adds up every batch there has been.
4. **Key every alert.** Make one key for each kind, store, item, batch and day, and make the key the alert record's name. Look it up before writing. If two runs write at the same moment, iVendNext refuses the second.
5. **One draft per store and day, stamped.** A transfer request (`material_request_type` *Material Transfer*, `docstatus` 0) titled `PP-STK ⟨store⟩ ⟨day⟩`, its lines each with `from_warehouse` and `warehouse`. A transfer request has no remarks field; its title is kept as given. A later run the same day adds its lines to that draft. **A request has an item once**: the retailer's buying setting *allow multiple items* is off by default, and the site refused a second row. A second batch of an item joins its row, and the run adds the quantity. If an item is already there for another move, the run leaves it off, and its alert says so. A line has no batch column, so name the batch in the line's description (`PP-STK batch ⟨batch⟩`) and read it back to know a batch is asked for.
6. **Change only your drafts.** A request without your stamp belongs to a person: never read it or change it. Never change a submitted request. Before adding a line, look at your open requests for that store: drafts, and submitted ones not yet transferred, stopped or canceled. Do not add a line that is already there, so tomorrow's alert joins today's request.
7. **Write the lines before the alerts.** A run that stops in between finds its lines next time and writes only the alerts.
8. **Never submit.** Send `docstatus` 0 on insert and never send it on an update.
9. **Tell people through your record.** Add a manifest notification on your alert type, event *New*, to a role of yours and to a link-to-user field of the alert.
10. **Run it on a schedule.** Any scheduler; one cron line is in the sample's README. Run one copy per retailer.

<a id="draft-a-purchase-request"></a>
## Draft a purchase request

The same call drafts a request to buy (`samples/s94_assortment_planning/buy.py`, `body`):

```
POST /api/resource/Material Request
  {"material_request_type": "Purchase", "company": "Harbour Lane", "transaction_date": "2027-02-12", "schedule_date": "2027-03-01",
   "title": "Submit by 22 Feb 2027: Oak Street, Spring launch",
   "items": [{"item_code": "OAT", "qty": 3, "uom": "Case", "conversion_factor": 12, "warehouse": "Oak Street - HL", "schedule_date": "2027-03-01"}]}
```

- **Name the store on each line, and leave the header's `set_warehouse` out.** iVendNext takes an open draft to buy whose header names a store for that store's own daily order. While one is open, *Draft the order* and `replenishment_draft` draft nothing more for that store. A person who saves the draft in Desk leaves the header empty too.
- **Send the buying unit** (`uom`, `conversion_factor`) with the quantity in it. 3 cases of 12 stand as 36 on the line, and the order keeps the cases.
- **Raise a line to the item's least order** (`min_order_qty`, in stock units) before you round it up to whole cases. *PO Builder* tries one order a supplier, and one line under the least order leaves out that supplier's whole order.
- **A date before today is refused.** Send today instead, and say that it is late.
- **500 lines save in 2.4 seconds, 2,000 in 7.3** (a transfer: 1.4 and 5.9).
- **Put a field of your own on the request** that names your record (`custom_fields`, with `no_copy` so that a duplicate does not carry it). A run that was cut off finds what it drafted already, and your record lists its requests.

## The settings

One record of your settings type, named `Default`, with:

- enabled;
- the source warehouse (the service moves low stock from here to the store);
- an optional clearance warehouse (the service moves a near-expiry batch there from the store);
- the days before expiry;
- the stores watched (a table; empty means every store except the source and the clearance);
- an optional user who is also told.

## The alert

One record of your alert type for each alert, named by its key, with:

- the kind (*Low stock* or *Near expiry*);
- the store, the item and the batch;
- the quantity: the store's projected stock; for a batch, its quantity in the store, or its total when that is not known;
- whether that quantity is the store's figure (not the batch's total);
- the reorder level and the expiry date;
- the day;
- the transfer request it is on;
- the user who is also told.

## What iVendNext needs from you

- **The role's rights** are in the manifest (`role_rights`): read on Warehouse, Item, Bin and Batch; read, create and write on Material Request. The administrator gives none; the retailer makes the integration user and its key (the app has no event feed, so the install makes no user) ([the integration user recipe](integration_user.md)). Say what they reach: the key can change **any** draft transfer request in the retailer's iVendNext.
- **The settings filled in and enabled**, and the alerts role given to named people.
- **Reorder rows on the items**, and the retailer's automatic reorder left **off**, or both ask for the same stock.

## Limits to tell the customer

- **Sales since the last till close.** A till sale counts once the books have posted it, so a draft clearance move can include packs already sold. Submit it after the till day closes. It can also include packs picked for an order, or paid for and not yet collected: lower the quantity first.
- **Standard reorder submits.** The standard automatic reorder submits its request, never a draft (run on a sandbox: the card *A reminder for each store when stock is below its level*). This app lets a person check the request first.
- **The alert record is what is announced.** It names the store, the item and the batch. The retailer's administrator can also set a plain notification on a batch in Desk (the card *A notification a number of days before a date on a retailer's record*).
- **The Administrator is never told by role.** iVendNext leaves its built-in *Administrator* out of a role's recipients (read on a sandbox, 2026-10-16: no bell entry until the role went to a named user); give the role to named people.
- **A request line has no batch column.** Its description names the batches; the person picks them when the stock moves.
- **A request has an item once.** An item low in a store and near expiry there on the same day gets one line; the other alert has none.
- **The default stores.** By default, the app watches every warehouse that is not a group (transit included), except the source and the clearance. List the stores to be exact.
- **A draft reserves nothing.** Low stock compares projected stock, which counts a submitted request, so the item stops being low once a person submits.
- **One alert per day.** An item still low tomorrow gets a new alert, which joins the request already open for it.
- **A row's warehouse group is not used**: the app compares the store's stock with its level.
- **The day is the service's.** Its clock, not the retailer's.

## Tell the customer

You get an alert before stock runs low or a batch expires, and a draft transfer request that a person checks, changes and submits before anything moves. Settle these with the retailer before you build: the source warehouse, the days before expiry, whether near-expiry stock is moved to a clearance warehouse or only announced, and who is told.

## Technical notes

- Proven on a sandbox site, before 0.2.4 changed how a batch's quantity is read (2026-10-16, POS 2.0.0.648, `samples/s27_stock_alerts/README.md`): install; a planted low stock and a batch expiring in 20 days gave 2 alerts and 1 draft with 2 lines, a second run nothing new, the next day's alerts joined the same draft, the bell reached the role's holder and the user named, a request submitted by a person was left as it was, and the uninstall removed the app's records. Not all the planted stock can go: iVendNext keeps a stock movement's history. So the canceled stock entries, their batch records and ledger rows stay, and the test batches and item stay disabled.
- The batch quantity of 0.2.4, proven on a test site (2026-12-22, a development build of POS 2.0.0 of 16 December): of 20 packs of one lot received, the alert and the draft request, made afresh after each step, said 20 with an open pick list of 3 and an invoice made outside the till that moved no stock, 15 after a delivery note of 5, and 13 after a till sale of 2 once it was posted to the books.
- Everything is the record API (`/api/resource/…`) but one published call, `get_batch_qty`; no report is run.
