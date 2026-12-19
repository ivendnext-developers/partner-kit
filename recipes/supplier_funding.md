# Supplier-funded promotions and their claims

Supplier funding is the share of a promotion's discount that a supplier pays back to the retailer. This recipe records it beside the promotion that the retailer already made. When someone presses a Desk button, a hosted service works out the promotion's results and clashes. Once the promotion has ended, the service makes the supplier's claim, and the buyer sends it and settles it through an iVendNext workflow. **Reference implementation:** `samples/s70_supplier_funding/`.

**Doors it uses:**
- a Desk button (the Desk action extension point);
- a hosted service that answers presses;
- the record API's sums (with a child table's fields through its parent's list);
- a manifest with two record types that the app adds and three tables, a workflow, a save rule, a print format and two reports.

It adds nothing to the till.

**Who uses it:** the promotions team, weekly (they record the funding and press *Work out*); the buyer, at each supplier review (they send the claim and mark it *Agreed*).

**Who needs a licence** for *Supplier-funded promotions*: the app itself needs none. Its people: a Desk user for buyers and marketing. Suppliers: none, they get the statement outside iVendNext. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the workflow, the role *PP SPF Promotions*, a separate user for the app, and the button, and gives the app's roles their reads and look-ups.
2. **Give *PP SPF Promotions*** to the promotions team. Buyers keep *Purchase Manager*.
3. **On each funded promotion,** make a *Promotion funding* (below), and set it *Agreed* once the supplier accepts the terms. On a promotion of your own that no supplier pays for, make one too, with *The supplier pays* set to *Nothing (our own promotion)* ([below](#your-own-promotions)).
4. **After the promotion's last day,** press *Work out* again: the service makes the claim in *Draft*. The buyer opens it from the funding's *Connections* (or the *Supplier claims* list), sends it, and marks it *Agreed*.

## The funding

There is one *PP SPF Funding* for each promotion and supplier. It has:

- the promotion (the engine's *Promotion Bonus Buys Master*, which must have its start and end dates);
- the supplier who pays;
- how they pay: *Per unit sold*, *Share of the discount* or *Fixed sum*, each with a separate field, or *Nothing (our own promotion)*;
- the cap;
- the items the supplier funds (empty: every item on the promotion);
- the funding of the last similar promotion, for the forecast.

Its *Status* is *Proposed* until the supplier accepts, then *Agreed*. The press sets *Ended* when it makes the claim.

**Work out** writes, in one save (its answer starts with what happened to the claim):

- the promotion's description and dates;
- the **results** for the funded items at the promotion's stores in its dates: units, sales before tax, sales, the discount the promotion gave, the funding, the net cost (discount less funding), and the cost and the margin with funding. They also include the units in the same number of days just before, the **lift** on them (*+12.5%*, or *No sales before* when nothing sold in those days, as on a new item: there is nothing to compare), and the last similar promotion's units and funding as the **forecast**;
- the **clashes:** every other active promotion on a funded item, at a shared store, on a shared day;
- a **summary** in one paragraph.

An unchanged result is not written again.

![A promotion funding's results after Work out, on a demo site: units, sales, discount, funding, net cost, margin, and Lift in units reading No sales before for a new item](../samples/s70_supplier_funding/screenshots/01_results.png)

![The other promotions on the same item and store in the same days](../samples/s70_supplier_funding/screenshots/02_clashes.png)

## The claim

There is one *PP SPF Claim* for each funding. The press makes it in *Draft* once the promotion has ended with its funding *Agreed*. Each press works it out again while it is a draft:

- by store and item: the units the promotion gave less those returned, the discount less what returns took back, and the amount;
- then the claim, with the cap applied to the whole.

**Send** and **Agree** (Purchase Manager) move it on. Once it is sent, a save rule locks its figures, and a press leaves it as sent. **Reopen** (Purchase Manager, while *Sent*) puts it back in *Draft*. When the accounts team books the credit note, they type its number on the claim. Its print, *PP SPF Supplier claim*, is the statement the buyer sends.

![A Supplier claim with the cap applied and the credit note number](../samples/s70_supplier_funding/screenshots/04_claim.png)

## Your own promotions

A promotion that no supplier pays for gets its results the same way. Make a *Promotion funding* on it with *The supplier pays* set to **Nothing (our own promotion)**: the form then asks for no supplier, status or cap.

![The supplier pays set to Nothing (our own promotion), with its help text](../samples/s70_supplier_funding/screenshots/03_own_promotion.png)

*Work out* writes the same results and clashes; the funding is 0, the net cost is the discount the promotion gave, and the margin is sales less cost. It never makes a claim, however often you press. Its supplier and status are not used: the form's header and the funding list mark it **Our own promotion**, and the *Promotion results* list shows the supplier blank and the status *Proposed* (or what they were, on a funding switched to our own).

The *Promotion results* list then shows the retailer's own promotions beside the funded ones, so the team compares them in one place.

![The Promotion results list at 1440 pixels: a funding of the retailer's own promotion and a funded one, each with its units sold, sales before tax, discount, funding, net cost, margin and Lift in units](../samples/s70_supplier_funding/screenshots/05_results_list.png)

On a promotion suppliers fund in part, a funding of your own with no items gives the whole promotion's units, sales and lift; its net cost and margin leave out what the suppliers pay, so read them beside their fundings.

## The calendar

For a calendar of the promotions, use iVendFramework's **Calendar View**, made in Desk on *Promotion Bonus Buys Master* with its start and end dates. There is nothing to build.

## Limits

- **A claim is per promotion,** over its whole dates. A monthly claim on a long promotion is a partner's version.
- **The promotion needs its dates** (*Has Valid Date*): a promotion with none has no period to claim.
- **A late return.** A return after the claim is sent does not come off the sent claim. The press says what the sales give now, and the buyer may reopen a claim that is still in the *Sent* step.
- **Two suppliers on one promotion:** each funding lists only its supplier's items, or each supplier is claimed for every unit.
- **Units on the promotion** are what the till recorded the promotion gave on each line: one row a line, its units counting the bought unit and the discounted one together (two on a line of a buy-one-get-one, read on release 26.12.0).
- **Margin** is at today's cost: each store's valuation rate when someone presses *Work out* (the till's lines carry no cost), else the item's. With no cost for a unit sold, the margin stays blank.
- **One currency:** the press does not add up a promotion whose stores keep two currencies, and says so. Give the stores of each currency a separate promotion.
- **What the till recorded:** an online order's promotion is in the results, not in the claim. On a buy-one-get-another deal, a return of the bought item that takes back the free item's discount is not seen, so the claim keeps that discount.

## Technical notes

- **The promotion's rows, added up:** `GET /api/resource/POS Invoice` with `fields` `` `tabTransaction Promotion Bonus Buys Detail`.store as store ``, `` …item_code as item ``, `` sum(…quantity) as units ``, `` sum(…discount_amount) as discount `` and `group_by` the row's store and item, filtered by the parent's `docstatus` 1, `is_return` 0 (a return copies its sale's rows) and dates and by `["Transaction Promotion Bonus Buys Detail", "promotion_name", "=", <promotion>]`. The row keeps its amounts as text: the sum reads them as numbers. Only the till's sales carry these rows: the customers' release has no such table on Sales Invoice.
- **The returns:** the till's returns since the promotion began with their lines (`return_against`, the line's `pos_invoice_item`, `qty`), then, for the sales they return, the sold lines (`idx`, `qty`) and the promotion's rows (`item_row_reference` is the line's `idx`).
- **The results:** the funded items' lines on POS Invoice and on Sales Invoice with `is_consolidated` 0 (a till's day close copies the till's sales into a separate invoice), added up by item and store (`sum(qty)`, `sum(base_net_amount)`, `group_by` the line's `item_code` and `warehouse`) and counted (`count(distinct name)`), at the promotion's stores, returns included, as they reduce the sum. The till's lines carry no cost (`incoming_rate` is 0 on a POS Invoice), and v16 refuses an expression inside a sum, so the cost is the store's *Bin* `valuation_rate` (else the Item's) times the units.
- **The clashes:** every active promotion, with its buy and get rows and its stores, through the promotion's list with each table's fields.
- **A long list** of items or sales is cut by bytes (2,000 to a read), so each address stays under 4 KB.
- **What it sends outside:** nothing to anyone else. The service reads the site as the app's user, as totals by store and item, and writes the app's funding and claim records.
