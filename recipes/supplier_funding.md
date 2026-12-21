# Supplier-funded promotions and their claims

Supplier funding is the share of a promotion's discount that a supplier pays back to the retailer. This recipe records it beside the promotion that the retailer already made. When someone presses a Desk button, a hosted service works out the promotion's results and clashes. Once the promotion has ended, the service makes the supplier's claim. The buyer checks and sends it with a second button, and settles it through an iVendNext workflow. **Reference implementation:** `samples/s70_supplier_funding/`.

**Doors it uses:**
- two Desk buttons (the Desk action extension point);
- a hosted service that answers presses;
- the record API's sums (with a child table's fields through its parent's list);
- a manifest with two record types that the app adds and three tables, a workflow, a save rule, a print format and three reports.

It adds nothing to the till.

**Who uses it:** the promotions team, weekly (they record the funding and press *Work out*); the buyer, at each supplier review (they check and send the claim, and mark it *Agreed*).

**Who needs a licence** for *Supplier-funded promotions*: the app itself needs none. Its people: a Desk user for buyers and marketing. Suppliers: none, they get the statement outside iVendNext. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the workflow, the role *PP SPF Promotions*, a separate user for the app, and the two buttons, and gives the app's roles their reads and look-ups.
2. **Give *PP SPF Promotions*** to the promotions team. Buyers keep *Purchase Manager*.
3. **On each funded promotion,** make a *Promotion funding* (below), and set it *Agreed* once the supplier accepts the terms. On a promotion of your own that no supplier pays for, make one too, with *The supplier pays* set to *Nothing (our own promotion)* ([below](#your-own-promotions)).
4. **After the promotion's last day,** press *Work out* again: the service makes the claim in *Draft*. The buyer opens it from the funding's *Connections* (or the *Supplier claims* list), presses **Check and send**, and marks it *Agreed* once the supplier accepts it.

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
- the **results** for the funded items at the promotion's stores in its dates: units, how many of them were on the promotion, sales before tax, sales, the discount the promotion gave, the funding, the net cost (discount less funding), and the cost and the margin with funding. They also include the units in the same number of days just before, the **lift** on them (*+12.5%*, or *No sales before* when nothing sold in those days, as on a new item: there is nothing to compare), and the last similar promotion's units and funding as the **forecast**;
- the **clashes:** every other active promotion on a funded item, at a shared store, on a shared day;
- a **summary** in one paragraph.

An unchanged result is not written again.

![A promotion funding's results after Work out, on a demo site: units sold, units on the promotion, sales, discount, funding, net cost, margin, and Lift in units reading No sales before for a new item](../samples/s70_supplier_funding/screenshots/01_results.png)

![The other promotions on the same item and store in the same days](../samples/s70_supplier_funding/screenshots/02_clashes.png)

## Which sales count

The till's own rule for what a supplier pays, which its *Supplier Promotion Claims* report also follows:

- **An order counts once, when it is placed,** also before it is handed over. The till books the order, its delivery and the delivery's invoice; they are one sale. A changed order counts as it was last changed, and a cancelled one drops out.
- **A line counts for the claim only at the promotion's own price.** A line that a markdown or the staff rate took lower stays in the units sold, but the supplier does not pay for it.

## The claim

There is one *PP SPF Claim* for each funding. The press makes it in *Draft* once the promotion has ended with its funding *Agreed*. Each press works it out again while it is a draft:

- by store and item: the units the promotion gave less those returned, the discount less what returns took back, and the amount;
- then the claim, with the cap applied to the whole.

The buyer (Purchase Manager) presses **Check and send**. Days can pass between *Work out* and the send, so the press works the claim out again first:

- **the same amount:** the claim is *Sent*, at that one press, and the buyer gives the supplier its print. Its lines are brought up to date, so a claim at its cap, or for a fixed sum, shows the latest returns;
- **another amount** (goods came back, an order was cancelled or changed, the rate or the cap changed): the claim stays in *Draft* with the new figures, and the message says what it was and what it is now. The buyer looks it over and presses again.

**Agree** (under *Actions*) moves it on. Once it is sent, a save rule locks its figures, and a press leaves it as sent. **Reopen** (under *Actions*, while *Sent*) puts it back in *Draft*. When the accounts team books the credit note, they type its number on the claim. Its print, *PP SPF Supplier claim*, is the statement the buyer sends.

![A Supplier claim with the cap applied and the credit note number](../samples/s70_supplier_funding/screenshots/04_claim.png)

## Your own promotions

A promotion that no supplier pays for gets its results the same way. Make a *Promotion funding* on it with *The supplier pays* set to **Nothing (our own promotion)**: the form then asks for no supplier, status or cap.

![The supplier pays set to Nothing (our own promotion), with its help text](../samples/s70_supplier_funding/screenshots/03_own_promotion.png)

*Work out* writes the same results and clashes; the funding is 0, the net cost is the discount the promotion gave, and the margin is sales less cost. It never makes a claim, however often you press. Its supplier and status are not used: the form's header and the funding list mark it **Our own promotion**, and *Work out* sets the same status, so the *Promotion results* list reads it too, with the supplier blank.

The *Promotion results* list then shows the retailer's own promotions beside the funded ones, so the team compares them in one place. *Promotions by lift* is the same list sorted by lift, the largest first; a promotion with nothing sold before reads *No sales before* there, between those that rose and those that fell.

![The Promotion results list at 1440 pixels: two funded promotions and one of the retailer's own, each with its units sold, units on the promotion, sales before tax, discount given, funding and net cost](../samples/s70_supplier_funding/screenshots/05_results_list.png)

On a promotion suppliers fund in part, a funding of your own with no items gives the whole promotion's units, sales and lift; its net cost and margin leave out what the suppliers pay, so read them beside their fundings.

## The calendar

For a calendar of the promotions, use iVendFramework's **Calendar View**, made in Desk on *Promotion Bonus Buys Master* with its start and end dates. There is nothing to build.

## Limits

- **A claim is per promotion,** over its whole dates. A monthly claim on a long promotion is a partner's version.
- **The promotion needs its dates** (*Has Valid Date*): a promotion with none has no period to claim.
- **A late return.** A return after the claim is sent does not come off the sent claim. *Work out* on the funding says what the sales give now; while the claim is still *Sent*, the buyer may reopen it, then check and send it again.
- **Two suppliers on one promotion:** each funding lists only its supplier's items, or each supplier is claimed for every unit.
- **Units on the promotion** are what the till recorded the promotion gave on each line: one row a line, its units counting the bought unit and the discounted one together (two on a line of a buy-one-get-one, read on release 26.12.0).
- **A coupon on top of the promotion:** the line claims nothing, because what the promotion took off is not told apart from the coupon.
- **Margin** is at today's cost: each store's valuation rate when someone presses *Work out* (the till's lines carry no cost), else the item's. With no cost for a unit sold, the margin stays blank.
- **One currency:** the press does not add up a promotion whose stores keep two currencies, and says so. Give the stores of each currency a separate promotion.
- **What the till recorded:** an online order's promotion is in the results, not in the claim. On a buy-one-get-another deal, a return of the bought item that takes back the free item's discount is not seen, so the claim keeps that discount.

## Technical notes

- **A figure a step uses is checked at that step.** The step to *Sent* belongs to the app's role alone, and its `condition` asks for two things on the claim as it was saved before: the hidden `checked_move` names the step, and an installed app's own user saved it last. *Check and send* (`POST /spf/send`, a service and secret of its own) works the claim out, writes the figures with the mark, then takes the step; each write carries the claim's `modified`, so it never writes over someone's edit. No person is offered the step, the Administrator included. Copy `send_claim`, `move` and `unmark` from `service/app.py` into any app whose person's step passes on a figure worked out earlier.

- **The promotion's rows, each beside its line:** `GET /api/resource/POS Invoice` with `fields` from both tables: the row's `store`, `item_code`, `item_row_reference`, `quantity` and `discount_amount` (`Transaction Promotion Bonus Buys Detail`), the line's `idx`, `item_code`, `qty`, `rate`, `price_list_rate`, `custom_mpos_typed_rate` and `pricing_rules` (`POS Invoice Item`), and `` count(`tabPOS Invoice`.name) as n ``, with `group_by` all but the count. A row is paired with every line of its sale, so keep the pairs where `item_row_reference` is the line's `idx`. The row keeps its amounts as text. Filter by the parent's `docstatus` 1, `is_return` 0 (a return copies its sale's rows), dates and `transaction_mode` not *Delivery* or *Quotation*, and by `["Transaction Promotion Bonus Buys Detail", "promotion_name", "=", <promotion>]`.
- **The promotion's own price:** the line's list price (or a lower price typed at the till) less its `rate`, times its `qty`, is the row's `discount_amount` to a cent a unit. The staff rate leaves no mark on the line, so this sum is the test.
- **Orders:** a delivery is a POS Invoice with `transaction_mode` *Delivery*. A changed order is a new one whose `custom_pos_recall_reference` names the order it replaced; both stay submitted. A cancelled order has a return in mode *Order* against it. The Sales Invoice that a delivery makes is not `is_consolidated`: its lines name a `sales_order`, which the till's order holds in `custom_sale_order_reference_number`.
- **The returns:** the till's returns since the promotion began with their lines (`return_against`, the line's `pos_invoice_item`, `qty`), then, for the sales they return, the sold lines (`idx`, `qty`) and the promotion's rows (`item_row_reference` is the line's `idx`).
- **The results:** the funded items' lines on POS Invoice and on Sales Invoice with `is_consolidated` 0 (a till's day close copies the till's sales into a separate invoice), added up by item and store (`sum(qty)`, `sum(base_net_amount)`, `group_by` the line's `item_code` and `warehouse`) and counted (`count(distinct name)`), at the promotion's stores, returns included, as they reduce the sum. The till's lines carry no cost (`incoming_rate` is 0 on a POS Invoice), and v16 refuses an expression inside a sum, so the cost is the store's *Bin* `valuation_rate` (else the Item's) times the units.
- **The clashes:** every active promotion, with its buy and get rows and its stores, through the promotion's list with each table's fields.
- **A long list** of items or sales is cut by bytes (2,000 to a read), so each address stays under 4 KB.
- **What it sends outside:** nothing to anyone else. The service reads the site as the app's user, as totals by store and item, and writes the app's funding and claim records.
