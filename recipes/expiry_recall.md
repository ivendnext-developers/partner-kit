# Expiry and recall: block recalled lots and record their disposal

A regulator recalls a batch; a delivery arrives with six weeks of shelf life; expired stock must be destroyed in front of an inspector. This recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who builds expiry and recall for a pharmacy, a grocery or any retailer that sells lots with an expiry date.

**Reference implementation:** `samples/s40_expiry_recall/` (*Expiry and recall*). It has five Desk buttons, three document checks (a goods receipt, a stock entry, a stock count), five record types and one small service. Its App library copy is *Expiry and recall* (`ivendnext_rcl`).

**The four rules, here.** Your service's code never runs inside the retailer's iVendNext: Desk calls it when a button is pressed, and iVendNext asks it before a document is submitted. Your service writes only the app's records and one field of the retailer's (a lot's `disabled`), with its key and its rights. It never touches money.

**Who needs a licence** for *Expiry and recall*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the officer, the store and the clerk see

| Who | Where | What |
|---|---|---|
| Recall Officer | a **Recall Notice**: the regulator's reference, class, depth, when it was received, the lots | **Block these batches**: the lots switched off at every till at once; each store's stock found; the customers supplied listed; a **Store Progress** record per store; the clock filled from the class, and again when the class or the time received is corrected (a date typed by hand stays). Then **Move to quarantine**: every store's stock of the lots moved into its quarantine store. Then **Prepare the disposal** (where every recall's disposal starts): a **Disposal Record** per quarantine store, filled with the store, *Recalled* and each lot with its count, opened |
| each store's stock keeper | its **Store Progress** | the quantity found and what *Move to quarantine* moved (*Done* when the store has none); what it moves manually, it writes there |
| Recall Officer | a **Disposal Record**, then the regulator's visit | the record locks once the visit is recorded; **Make stock entry** then takes its lines off the store's stock, by one issue naming the record |
| pharmacist | an **Expiry Worklist** | **Refresh**: lots near expiry per store, each lot price and its last day where it has one (the retailer's default selling list first, never a price made for one customer or supplier; the row then reads *Marked down*), and medicine lots with no expiry date |
| goods-in clerk | a **Purchase Receipt** | the lot, *Pack expiry* and the Letter of Undertaking's days in the grid; refused when short-dated, unless the line carries the letter's days |

## Steps

1. **Declare the doors in your manifest** (sample S40's `manifest.json`): four `desk_action` services and their five buttons (one service may answer two buttons: the record type sent says which), on your app's record types (a record type that is never submitted ticks *on a draft*), and two `doccheck` services:

   ```json
   {"key": "receipt", "point": "doccheck", "endpoint_url": "https://your.server/check/receipt", "timeout_seconds": 6,
    "settings": {"record_type": "Purchase Receipt",
                 "send_fields": "name, supplier, posting_date, is_return, supplier_delivery_note, items(item_code, qty, batch_no, serial_and_batch_bundle, acme_rcl_pack_expiry, acme_rcl_lou_days)",
                 "on_validate": false, "fill_fields": ["acme_rcl_short_dated"]}}
   ```

   A field you add to a retailer's table (`acme_rcl_pack_expiry` on the receipt's lines) may be sent; `fill_fields` names only fields on the record itself.
2. **Block with the row as read.** Write `{"disabled": 1, "modified": <the lot's modified as read>}`, so an edit made meanwhile is never written over. **Save it with `POST /api/method/ivendnext_mpos.api.v1.bulk_update`:** iVendNext answers a `PUT` with the whole lot, its supplier with it, and this call answers only what was refused (`save` in `service/app.py`). ⚠ It answers 200 to a refusal too: read `failed_docs` ([the reasons in it](bought_together.md)). ⚠ On release 26.12.0 a refusal that comes after the record was written leaves the write in place, where a `PUT` takes it back; from release 27.1.0 this call takes it back too. S40 is safe with both: a lot it unblocked is always blocked again. **Never save a lot with no expiry date:** with *Has Expiry Date* on and a shelf life set, iVendNext fills it from the manufacturing date plus the shelf life, a guess.
3. **Move to quarantine in one press.** A blocked (disabled) lot cannot be picked on a Desk transfer, and version 16 refuses any move of it, so the service moves the stock itself. It makes one Material Transfer per company, with a row per selling store and lot (`use_serial_batch_fields: 1`, `batch_no`, submitted as it is made). It unblocks the lots only around its transfers, and blocks them again in a `finally`. Move the ledger's stock less what a till sale whose day is still open handed over: the day's close takes that from the store. The app's role needs create and submit on Stock Entry and on Serial and Batch Bundle. iVendNext answers the entry you make with the whole entry, each line's cost with it, and release 26.12.0 has no call that answers its name alone: say so where you say what leaves the site. From release 27.1.0 [`insert_many`](../contracts/pages/one_figure.md#a-record-made-its-name-back) does. Read and save the notice without its tables, or the customers already on it come back too.
   **Fill the disposal, then issue it.** Desk's search hides a blocked lot, so the officer cannot pick it on a disposal record. Instead, *Prepare the disposal* makes the record from the ledger: one record per quarantine store, with a line per lot and the store's count. (The app's role creates the record and never edits it.) Tell the officer to start every recall's disposal there. Before recording the visit, the officer sets each count to what was destroyed. The counts lock at the visit; if a line is wrong after it, the administrator deletes the record and the officer prepares it again.

   Before the issue, read from the ledger what each lot has in the record's store, and never ask for more. Where the site allows negative stock, it would book the difference. A workflow transition calls no service, so *Make stock entry* is a button shown in the *Visit recorded* state (`"states"` on the button). It posts one Material Issue that names the record, and unblocks the lots only around that post, as for the move. A `links` row from the record to Stock Entry (`link_fieldname` the Stock Entry's field naming the record) lists it under *Connections*.
4. **Trace from the stock ledger,** not from the lot read. The retailer's lot read (`/api/method/ivendnext_mpos.api.v1.get_batch_qty`) leaves out a disabled lot unless you send `for_stock_levels`, so after the block it reads nothing. Read the bundles instead, with their lot rows:

   ```python
   rows("Serial and Batch Bundle", ["name", "voucher_type", "voucher_no", "warehouse",
                                    "`tabSerial and Batch Entry`.batch_no", "`tabSerial and Batch Entry`.qty"],
        [["Serial and Batch Entry", "batch_no", "in", lots], ["docstatus", "=", 1], ["is_cancelled", "=", 0],
         ["voucher_type", "!=", "Pick List"]])
   ```

   **Count each pack that left once.** Some bundles in that read name a lot and move no stock. Read the POS Invoices the bundles name with their `transaction_mode` and `consolidated_invoice`, and which of the Sales Invoices have `update_stock` 0:

   | The bundle's document | What it is | What to do |
   |---|---|---|
   | a **Pick List** | packs set aside for an order, still in the store until its delivery | leave it out of the read (the last filter above) |
   | a **POS Invoice** in `transaction_mode` *Delivery* | the till's own document for an order handed over, or for a sale paid earlier and collected. The delivery note made with it carries the same packs | leave it out of the stock and of the customers |
   | another **POS Invoice**, with `consolidated_invoice` set | a sale already posted with something still to collect: these packs are in the store, reserved | out of the stock and of the customers, and see below |
   | a **Sales Invoice** with `update_stock` 0 | the same sale's invoice (a delivery note books what was taken at once), or its refund | the same |
   | any other **POS Invoice** | a till sale whose day is still open | out of the stock, in the customers (below) |

   **iVendNext refuses to move what the third and fourth kinds hold.** Its own lot check counts their packs as gone, so a transfer of everything the store has is refused as negative stock, for every store on it. Ask for the store's stock less those rows' total (a refund's row gives its packs back), and tell the store to carry the rest by hand.

   An app that takes the *Delivery* document for a sale still to be posted keeps those packs back for good: recalled packs stay on the shelf. (S40 did until 1.3.6; `recall.py` `read_as`, `held` and `movable`, tests `tests/test_handed_over.py`.) Cut a long `in` list by its bytes: a customer's site refuses a request line over 4,094 bytes (`service/app.py` `_chunks`).

   Leave a POS sale's bundle out of the stock (it books nothing until the day's sales are merged). For the customers, keep both: when a POS day closes iVendNext moves the sale's bundle onto the day's merged invoice, so a till sale is listed under its POS sale before the close and under the merged invoice after it, never twice (a walk-in sale's merged invoice names the walk-in customer).
5. **Judge a receipt by the lot's expiry,** counted from today. The lot has its expiry date, typed where it was made (Desk's lot, the Handheld's new lot). A date printed on the pack and typed on the line (`acme_rcl_pack_expiry`) must match it; a blank one asks for nothing, since the Handheld has no such box. Put the lot, the pack's date and the Letter of Undertaking's days in the receipt's grid (`in_list_view` with `columns`, and a property setter for `batch_no`): Desk draws columns while their widths add up to 10. Show every reason that fits in a refusal's 140 characters. Count days left from the later of today and the posting date, so a backdated receipt lets nothing older in. An expired lot is refused before any exemption or letter, and a line rejected whole is not judged.
6. **Flag the ERP, refuse the Desk.** iVendNext does not tell the check who called it through which door. So the settings name the ERP connector's users (never a person's login; compared without case). For those users the answer is `fill` (the problems in one field, at most 140 characters) instead of `refuse`. When there is no settings record, the app allows, because the customer has turned nothing on.

   **When the site refuses the app's key, answer 403, never a `refuse` of your own.** The same when it has handed over no key yet, or took a right away: nothing was judged, so the customer's *When the service is down* decides whether goods can be received, moved and counted ([rule guard](rule_guard.md), step 4). S40 refused every receipt, stock entry and count there until 1.3.11. ⚠ ***Read* on Item taken away brings no error:** the site still lists the items' names to every app, with the name alone, and an item then looks like one with no expiry date, so a short-dated lot goes in unseen. Take a row without the field you asked for as a right lost (`items` in `service/app.py`), and let the test call read one item the same way (`readable`).
7. **A witnessed disposal needs a visit.** This applies where the retailer chooses a witness rule. Treat as a disposal any material issue of a witnessed item. Treat as a disposal, too, any stock that leaves a quarantine store, and any blocked or expired lot that goes anywhere but a quarantine store, whatever the purpose. Refuse a disposal unless it names a record for the line's store that meets two conditions:
   - its workflow state is *Visit recorded*, with the officer, authority, date (not after the posting date) and signed form;
   - its lines still cover the lot and quantity, in the stock unit, after the earlier submitted issues that name the same record. If the item has no field for its schedules, refuse loudly. A class is often given once, to the medicine (the item's template) or to its item group: read those too (`schedules` and `listed_groups` in `service/app.py`), or a strength with a limit of its own leaves with no visit. Read that field alone, never the item's whole record: the record holds its costs, its suppliers and the customers' own codes for it (`schedules` in `service/app.py` reads a table and a plain field). Subscribe a third check on Stock Reconciliation: a count may not lower such stock.
8. **Lock the record, and check the lock.** A workflow's *allow edit* does not stop a save; the `locked_in_state` save rule does, and it is on from the install. The disposal check reads that rule and refuses every disposal if someone switches it off. The workflow is the customer's to change: let stock leave only at *Visit recorded*, never from a state you do not know, and name that state in the refusal.
9. **Leave out a price made for one customer or one supplier.** An Item Price that names a lot (`batch_no`) can be one customer's alone. It is not the lot's own price, and a worklist that reads it says *Marked down* for a lot that nobody marked down. Leave such rows out in the read itself (`GENERAL` in `recall.py`): a row that your service drops has already left the retailer's site. A whole price list that the retailer keeps for one customer is a selling list like the others, and this read still returns its prices.

   Of several rows on one list, show what the till charges for one stock unit: the item's stock unit, then the newest *Valid From* (`lot_prices` in `recall.py`). So read the row's unit too.

   ```python
   rows("Item Price", ["batch_no", "price_list", "price_list_rate", "currency", "uom", "packing_unit", "valid_from", "valid_upto"],
        [["batch_no", "in", lots], ["selling", "=", 1], ["customer", "is", "not set"], ["supplier", "is", "not set"]])
   ```
10. **Test it** on your laptop (S40's tests and canaries), then on a sandbox: install, the app's user and its rights, the consent, then the scenario below.

## Limits to tell the customer

- **A blocked lot typed on a Desk document** is refused from POS version 2.1.0.666. The online till never offers a disabled lot. From 2.1.0.666 the POS app refuses a disabled lot on every outgoing stock document, and an expired one too while *Allow Selling an Expired Batch* is off (chapter 9, *A lot that may not leave the store*). A Material Issue, a move into a quarantine store and a return to the supplier still pass, so the disposal check still guards them. On an older POS app such a Desk document still submits.
- **A worked-out expiry** is judged as it stands. A lot made with no expiry, for an item with a shelf life, gets its manufacturing date plus the shelf life: type the pack's date on the lot, or in *Pack expiry* on the receipt's line, when they differ.
- **An offline till** keeps a blocked lot until it syncs. Press **Block these batches** again after the tills sync: a sale they made offline is then traced (*Move to quarantine* traces nobody).
- **Packs set aside on a pick list** are counted and moved to quarantine with the rest. Tell the store, so it picks that order again from another lot.
- **Packs a sale to be collected later reserves** cannot be moved by the app, or by a Desk transfer, until that sale is refunded before it is collected. *Move to quarantine* names the store and the count, and the store carries them. If the customer collects another lot instead, the packs stay in that store's stock and off the disposal record.
- **A lighter class does not lift the visit.** A listed schedule counts on the item, its template, its item group and the groups above. So a strength in a lighter class is asked for the visit while its medicine has the listed schedule. To leave it out, put the listed schedule on each strength that needs the visit, not on the medicine, and give it to each strength added later. First take *Drug schedules* out of **Item Variant Settings**, if it is there: otherwise each save of the medicine writes its rows over its strengths'. Do the same with a group. If the list is blank, any schedule counts, one that only sets a limit too: with *No more than 20* on a wide group, ordinary medicines are asked for the visit, so write the controlled ones in **Schedules that need the visit**.
- **A refused draft** submitted again unchanged within 5 minutes gets the same answer (the document check's *asked once*): after the visit is recorded, the clerk submits the issue again after 5 minutes.
- **An ERP connector's stock entries** are flagged, never refused (SAP posts them every few minutes, as a separate user). While your service is down, the connector's stock entries go on and are flagged, like every other check here. A customer who sets *When the service is down* to refuse stops the sync as well.
- **A return to the supplier** is not checked as a disposal, nor is a Desk *Material Receipt*.
- **A disconnected app,** or one whose key the site refuses, has every check answered by its down answer. The app comes with the document going on, flagged: a short-dated receipt, a disposal with no visit and a count that lowers such stock then go through. iVendNext itself still refuses to receive an expired or a blocked lot, or to move one to another store (measured on release 26.12.0; see the first line of this list). *Sales to review* lists each document afterwards.
- **A recall reaching thousands of sales** may not finish within 10 seconds: press again.
- **A lot swapped inside a bundle** within 5 minutes is not asked about again (the check is sent the bundle, not its lots).
- **Customers supplied are health data.** Keep the notice to the Recall Officer and System Manager.

## What the customer sets

In the one settings record, *Default*: the hours from UTC at the store, the minimum shelf life at receipt, the near-expiry window, the quarantine stores, the ERP connector's users (never a person's login), each class's clock and depth, and who needs the regulator's visit. Then give the *PP RCL Recall Officer* role to whoever runs recalls and disposals.

## Technical notes

### What was proven where

- **Laptop:** S40's tests and canaries.
- **Our Pharmacy test bench** (2026-10-22, POS app at `84185344`), two full runs, each green: the install; a recall of two lots across two stores and three customers (a till sale whose day closed, a Desk invoice, a delivery); the till then offering no blocked lot and booking a good one; the quarantine move, a disposal refused without a record and with an unrecorded visit, and submitted once the visit was recorded, the record then locked; short-dated receipts refused and passed with a Letter of Undertaking; a worked-out expiry refused until the pack's was typed; the ERP's receipt flagged; both checks with the service down.
- **Our partner test bench** (2026-12-03, the App library's copy, update 1.0.9 → 1.0.10): the update keeps the receipt grid's new columns and *Letter of Undertaking (days)* shown; *Move to quarantine*, as the app's user, moved 16 packs from two stores into a quarantine store not ticked *Is Rejected Warehouse* in one transfer (2.5 s), the lot blocked again after, both stores *Done*; the same move typed manually was refused by the POS app's lot fence.
- **Not proven:** Handheld's receiving path (not installed on the bench).
