# Supplier-funded promotions: who pays, the claim from the sales, the results — the recipe

This recipe builds a promotion's supplier funding as a record beside the promotion the retailer already made, worked out by a hosted service when a Desk button is pressed: the promotion's results and clashes, and, once it has ended, the supplier's claim, sent and agreed through iVendNext's own workflow. **Reference implementation:** `samples/s70_supplier_funding/`.

**Doors it uses:** a Desk button (the Desk action extension point), a hosted service that answers presses, the record API's own sums (with a child table's fields through its parent's list), and a manifest with two record types of its own and three tables, a workflow, a save rule, a print format and two reports. It adds nothing to the till.

**Who meets it:** the promotions team, weekly (it records the funding and presses *Work out*); the buyer, at each supplier review (it sends and agrees the claim).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the workflow, the role *PP SPF Promotions*, the app's own user and the button, and gives the app's roles their reads and look-ups.
2. **Give *PP SPF Promotions*** to the promotions team. Buyers keep *Purchase Manager*.
3. **On each funded promotion,** make a *Promotion funding* (below) and set it *Agreed* once the supplier agrees.
4. **After the promotion's last day,** press *Work out* again: the claim is made in *Draft*; the buyer opens it from the funding's *Connections* (or the *Supplier claims* list), sends it and agrees it.

## The funding

One *PP SPF Funding* a promotion and supplier: the promotion (the engine's *Promotion Bonus Buys Master*, which must have its start and end dates), the supplier who pays, how (*Per unit sold*, *Share of the discount* or *Fixed sum*, each with its own field), the cap, the items the supplier funds (empty: every item on the promotion), and the last like promotion's funding for the forecast. Its *Status* is *Proposed* until the supplier agrees, then *Agreed*; the press sets *Ended* when it makes the claim.

**Work out** writes, in one save (its answer starts with what happened to the claim):

- the promotion's description and dates;
- the **results** for the funded items at the promotion's stores in its dates: units, sales before tax, sales, the discount the promotion gave, the funding, the net cost (discount less funding), the cost and the margin with funding, the units in as many days just before and the **lift** on them, and the last like promotion's units and funding as the **forecast**;
- the **clashes:** every other active promotion on a funded item, at a shared store, on a shared day;
- a **summary** in one paragraph.

An unchanged result is not written again.

![A promotion funding's results after Work out, on a demo site](../samples/s70_supplier_funding/screenshots/01_results.png)

![The other promotions on the same item and store in the same days](../samples/s70_supplier_funding/screenshots/02_clashes.png)

## The claim

One *PP SPF Claim* a funding, made by the press in *Draft* once the promotion has ended on agreed terms, and worked out again by each press while it is a draft: by store and item, the units the promotion gave less those returned, the discount less what returns took back, and the amount; then the claim, with the cap applied to the whole. **Send** and **Agree** (Purchase Manager) move it on; once sent, its figures are locked (a save rule) and a press leaves it as sent; **Reopen** (Purchase Manager, while *Sent*) puts it back in *Draft*. The credit note's number is typed on it when the accounts book it. Its print, *PP SPF Supplier claim*, is the statement the buyer sends.

## The calendar

One calendar of the promotions is iVendFramework's own **Calendar View**, made in Desk on *Promotion Bonus Buys Master* with its start and end dates. Nothing to build.

## Limits

- **A claim is per promotion,** over its whole dates. A monthly claim on a long promotion is a partner's version.
- **The promotion needs its dates** (*Has Valid Date*): a promotion with none has no period to claim.
- **A return after the claim is sent** is not taken off the sent claim; the press says what the sales give now, and the buyer may reopen it while it is *Sent*.
- **Two suppliers on one promotion:** each funding lists its supplier's own items, or each claims every unit.
- **Units on the promotion** are what the till recorded the promotion gave on each line. On a buy-one-get-one, the bought units and the free one are each a row of the promotion.
- **Margin** is at today's cost: each store's valuation rate when *Work out* is pressed (the till's own lines carry no cost), else the item's. With no cost for a unit sold, the margin is left blank.
- **One currency:** a promotion whose stores keep two currencies is not added up (the press says so); give each currency's stores a promotion of their own.
- **What the till recorded:** an online order's promotion is in the results, not in the claim. On a buy-one-get-another deal, a return of the bought item that takes back the free item's discount is not seen, so the claim keeps that discount.

## Technical notes

- **The promotion's rows, added up:** `GET /api/resource/POS Invoice` with `fields` `` `tabTransaction Promotion Bonus Buys Detail`.store as store ``, `` …item_code as item ``, `` sum(…quantity) as units ``, `` sum(…discount_amount) as discount `` and `group_by` the row's store and item, filtered by the parent's `docstatus` 1, `is_return` 0 (a return copies its sale's rows) and dates and by `["Transaction Promotion Bonus Buys Detail", "promotion_name", "=", <promotion>]`. The row keeps its amounts as text: the sum reads them as numbers. Only the till's sales carry these rows: the customers' release has no such table on Sales Invoice.
- **The returns:** the till's returns since the promotion began with their lines (`return_against`, the line's `pos_invoice_item`, `qty`), then, for the sales they return, the sold lines (`idx`, `qty`) and the promotion's rows (`item_row_reference` is the line's `idx`).
- **The results:** the funded items' lines on POS Invoice and on Sales Invoice with `is_consolidated` 0 (a till's day close copies the till's sales into an invoice of its own), added up by item and store (`sum(qty)`, `sum(base_net_amount)`, `group_by` the line's `item_code` and `warehouse`) and counted (`count(distinct name)`), at the promotion's stores, returns included, as they reduce the sum. The till's lines carry no cost (`incoming_rate` is 0 on a POS Invoice), and v16 refuses an expression inside a sum, so the cost is the store's *Bin* `valuation_rate` (else the Item's) times the units.
- **The clashes:** every active promotion, with its buy and get rows and its stores, through the promotion's own list with each table's fields.
- **A long list** of items or sales is cut by bytes (2,000 to a read), so each address stays under 4 KB.
- **What it sends outside:** nothing to anyone else. The service reads the site as the app's own user, as totals by store and item, and writes the app's own funding and claim.
