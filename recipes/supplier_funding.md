# Promotion funding: check an offer, read its results, claim from the supplier

Supplier funding is the share of a promotion's discount that a supplier pays back to the retailer. This recipe records it beside the promotion that the retailer already made. When someone presses a Desk button, a hosted service works out the promotion's results and clashes. Before the promotion's first day, the same button [checks the offer](#before-an-offers-first-day). Once the promotion has ended, the service makes the supplier's claim. The buyer checks and sends it with a second button, and settles it through an iVendNext workflow. A third button works out [what a coupon did](#a-coupons-results). **Reference implementation:** `samples/s70_supplier_funding/`.

**Doors it uses:**
- three Desk buttons (the Desk action extension point);
- a hosted service that answers presses;
- the record API's sums (with a child table's fields through its parent's list);
- a manifest with three record types that the app adds and seven tables, a workflow, a save rule, a print format and five reports.

It adds nothing to the till.

**Who uses it:** the promotions team, weekly (they check next week's offers, record the funding and press *Work out*), and after a coupon's campaign; the buyer, at each supplier review (they check and send the claim, and mark it *Agreed*).

**Who needs a licence** for *Promotion funding*: the app itself needs none. Its people: a Desk user for buyers and marketing. Suppliers: none, they get the statement outside iVendNext. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the workflow, the role *Promotions*, a separate user for the app, and the three buttons, and gives the app's roles their reads and look-ups.
2. **Give *Promotions*** to the promotions team. Buyers keep *Purchase Manager*.
3. **On each funded promotion,** make a *Promotion review* (below), and set it *Agreed* once the supplier accepts the terms. On a promotion of your own that no supplier pays for, make one too, with *The supplier pays* set to *Nothing (our own promotion)* ([below](#your-own-promotions)).
4. **After the promotion's last day,** press *Work out* again: the service makes the claim in *Draft*. The buyer opens it from the funding's *Connections* (or the *Supplier claims* list), presses **Check and send**, and marks it *Agreed* once the supplier accepts it.

## The funding

There is one *Promotion review* (`PP SPF Funding`) for each promotion and supplier. It has:

- the promotion (the engine's *Promotion Bonus Buys Master*, which must have its start and end dates);
- how the supplier pays: *Per unit sold*, *Share of the discount* or *Fixed sum*, each with a separate field, or *Nothing (our own promotion)*. It is chosen first: the form shows the supplier, the status and the cap once a supplier pays;
- the supplier who pays, and the cap;
- the items the supplier funds (empty: every item on the promotion);
- the funding of the last similar promotion, for the forecast.

Its *Status* is *Proposed* until the supplier accepts, then *Agreed*. The press sets *Ended* when it makes the claim.

**Work out** writes, in one save (its answer starts with what happened to the claim):

- the promotion's description and dates;
- the **results** for the funded items at the promotion's stores in its dates, without the goods that the promotion leaves out: units, the units the promotion priced, sales before tax, sales, the discount the promotion gave, the funding, the net cost (discount less funding), and the cost and the margin with funding. They also include the units in the same number of days just before, the **lift** on them (*+12.5%*, or *No sales before* when nothing sold in those days, as on a new item: there is nothing to compare), and the last similar promotion's units and funding as the **forecast**;
- **after the offer:** the change on [the same days last year](#after-the-offer), each store's figures, and how many sales and customers used it;
- the **clashes:** every other active promotion on a funded item, at a shared store, on a shared day;
- a **summary** in one paragraph.

An unchanged result is not written again.

![A promotion funding's results after Work out, on a demo site: units sold, units on the promotion, sales, discount, funding, net cost, margin, and Lift in units reading No sales before for a new item](../samples/s70_supplier_funding/screenshots/01_results.png)

![The other promotions on the same item and store in the same days](../samples/s70_supplier_funding/screenshots/02_clashes.png)

## After the offer

Was it worth it, and where? Press **Work out** on the Monday after. The results have the totals, and beside them:

| It shows | What it is |
|---|---|
| **Against last year** | the units against the same weekdays 52 weeks before, at the same stores. *Lift in units* compares with the days just before, where a season sells more by itself |
| **Last year's days** | which days they were, how many stores and items sold now and not then, and another promotion that some of last year's units sold on. A promotion that already ran on those days reads *On offer then too*, with no comparison |
| **Sales that used it**, **Customers who used it** | the till's sales that carry the promotion, and the different customers on them. **Sales with no customer named** says how many of those sales had none |
| **By store** | for each store, the lowest against last year first: units, the days before, last year, sales, discount, margin before the supplier's money, the sales that used it (*Used on*) and their customers (*People*) |

![A birthday offer's result, on a demo site: used on 5 sales by 3 customers, 6 units in the same days last year, +33.3% against last year, and last year's days](../samples/s70_supplier_funding/screenshots/10_last_year_and_customers.png)

![The same result by store: units, the days before, last year, sales, discount, margin, the sales that used it and the people on them, at two stores](../samples/s70_supplier_funding/screenshots/09_by_store.png)

- **A customer group's offer or a birthday offer** is read the same way: make a *Promotion review* on its promotion, with *Nothing (our own promotion)*.
- **A customer who used it at two stores** is one in the total and one at each store.
- **Customers are a number.** Your iVendNext counts them, and the service receives the count, never who they are.
- **While it runs,** last year has as many days as the promotion has run. Today is one of them and is not over, so the change reads low until it is.

To copy into your own app: `service/app.py` `used_by` (sales and customers counted by the site, orders once, the stores' walk-in accounts left out) and `result.py` `not_counted` (which orders the count leaves out).

## Before an offer's first day

Does the offer make money, and is there stock for it? Make a *Promotion review* on it as soon as its promotion is in Desk, *Active* or not, and press **Work out** before its first day. Your own promotions too.

| It shows | What it is |
|---|---|
| **What to look at** | the items below cost, by name; the margin in the offer beside the margin now; the stores short of stock; the stores that hold less than they sold on the last like promotion; another promotion that some of last year's units sold on |
| **Margin now**, **Margin in the offer** | what the units sold in the days compared earn, at the price list and at the offer's prices: before tax, less cost, as if every unit sold in a full deal. The supplier's money is in the second, up to its cap |
| **Units needed** | how many units, in the same mix, earn in the offer what those units earn now |
| **Days compared with** | the same weekdays a year before. For a new item, or a store opened since, as many days up to yesterday |
| **By item** | the price now and in the offer, the cost, what a unit earns now and will earn, the units sold then, and what to look at. Where stores differ, the store that earns the least |
| **By store** | the units sold then, on hand, on order, what the store sold on the *Last like promotion*, and what it is short of |

![An offer checked before its first day, on a demo site: 1 of 3 items below cost, 56.02 of margin in the offer beside 214.12 now, 333 units needed from 87, one store short of stock, and the days compared](../samples/s70_supplier_funding/screenshots/07_offer_check.png)

![The same check by item: the price now and offered, the cost, what a unit earns now and will earn, the units sold then, and what to look at](../samples/s70_supplier_funding/screenshots/08_offer_items.png)

- **Change the promotion and press again,** as often as you like. From the first day on, the check stays as it was, beside the results.
- **Next week's offers side by side:** the list *Offer checks*.
- **The last like promotion:** choose it on the funding, and each store shows the units it sold on it.
- **It is a sum, not a forecast.** It says what the offer does to the units that sold before, never how many more will sell.
- **Goods sold by weight** have no margin here. The till takes an offer off whole units only: at 20% off, 0.45 kg pays the full price. Give such goods a dated price instead.
- **Stock is today's, and the store's own.** What a depot holds for the stores, or a transfer has on the way, is not in it. Check again nearer the day.

To copy into your own app: `offer.py` `deal_price` (what one full deal costs, as the till prices 26 kinds of offer), `price_on` (the price list's row that the till picks) and `shares_of` (the tax in a price, read from the item's own sales).

## Which sales count

The till's own rule for what a supplier pays, which its *Supplier Promotion Claims* report also follows:

- **An order counts once, when it is placed,** also before it is handed over. The till books the order, its delivery and the delivery's invoice; they are one sale. A changed order counts as it was last changed, and a cancelled one drops out.
- **What the till gave counts, whatever the promotion holds now.** The service asks the sales which items the promotion was given on (`Service.given`), so an item taken off it, or moved out of its item group, stays in a claim not yet sent. The results are the goods that are on it.
- **A line counts for the claim only at the promotion's own price.** A line that a markdown or the staff rate took lower stays in the units sold, but the supplier does not pay for it.

## The claim

There is one *Supplier claim* (`PP SPF Claim`) for each funding. The press makes it in *Draft* once the promotion has ended with its funding *Agreed*. Each press works it out again while it is a draft:

- by store and item: the units the promotion gave less those returned, the discount less what returns took back, and the amount;
- then the claim, with the cap applied to the whole.

**Two things are said and never guessed into the amount** (`spf.notes_of`), in the answer and on the claim. *Came back without their sale*: units of the claim's items that the tills took back in the promotion's days with no sale named. *Billed twice?*: another funding of the same promotion on the same items, once its supplier agreed, or the promotion's own *Funded By Supplier* with a share. The buyer settles both with the supplier; the statement prints neither.

The buyer (Purchase Manager) presses **Check and send**. Days can pass between *Work out* and the send, so the press works the claim out again first:

- **the same amount:** the claim is *Sent*, at that one press, and the buyer gives the supplier its print. Its lines are brought up to date, so a claim at its cap, or for a fixed sum, shows the latest returns;
- **another amount** (goods came back, an order was cancelled or changed, the rate or the cap changed): the claim stays in *Draft* with the new figures, and the message says what it was and what it is now. The buyer looks it over and presses again.

**Agree** (under *Actions*) moves it on. Once it is sent, a save rule locks its figures, and a press leaves it as sent. **Reopen** (under *Actions*, while *Sent*) puts it back in *Draft*. When the accounts team books the credit note, they type its number on the claim. Its print, *Supplier claim*, is the statement the buyer sends.

![A Supplier claim with the cap applied and the credit note number](../samples/s70_supplier_funding/screenshots/04_claim.png)

## When the retailer changes the steps

The commonest change is a check before a claim is sent, for example by an area manager. The administrator (a System Manager) makes it in the workflow's own form: search Desk for **Workflow** and open the one for supplier claims. Desk shows each state and action there without the app's prefix.

1. **The role:** a role that is new to claims needs **Read** and **Write** on the claim, in **Role Permissions Manager**. Purchase Manager and Promotions have them.
2. **Document States**, **Add row**: type *Area manager checked* as the **State** and choose **Create a new Workflow State**. **Only Allow Edit For** is the area manager's role: nobody types anything on a claim that waits there. On the *Draft* row, set **Update Field** to *finished_as* and leave **Update Value** empty, so that a claim that comes back to *Draft* counts as not sent.
3. **Transitions**, **Add row** twice, both for that role: *Approve*, from *Draft* to *Area manager checked*, and *Reject*, from *Area manager checked* back to *Draft*. Do not copy the *Send* row's condition onto *Approve*: it reads the service's own mark, so nobody would be offered the step.
4. Change the **State** of the *Send* row from *Draft* to *Area manager checked*. Leave its role (the app's own) and its condition as they are: no person takes this step. With two checks, one after the other, it starts at the last. If the row stays at *Draft*, **Check and send** still sends a draft that nobody checked: the service has no right to read the workflow, so it cannot tell.
5. **Save.**

Then **Check and send** on a draft brings the claim up to date and says that another step comes first. On a checked claim it sends, as before. If the amount, the supplier or the terms changed while the claim waited, it writes nothing and says so: the area manager takes *Reject*, someone presses **Work out** or **Check and send** for the new figures, and the claim is checked again.

What the service does for it, to copy into your own app:

- **It asks whether the claim has finished, never whether it is a draft** (`spf.finished`). A state that the app does not know is a claim still to be sent.
- **Figures are worked out in the first state only.** In any other, both buttons compare, and never change an amount that somebody checked.
- **It writes its own finished mark** (`finished_as`), in the same save as its step to *Sent*. The site writes a state's **Update Field** only when a person takes the step under **Actions**, never when a service writes the state.
- **A step back needs the mark cleared.** *Reopen* is a person's step on a workflow that this version leaves alone, so the mark never counts in *Draft*, and each press there clears it. That is why the *Draft* row above has an **Update Field** with no value: without it, a claim that is reopened and checked with no press between reads as sent, and **Check and send** says to send it back to *Draft*.
- **The button stays until the claim is sent:** its conditions are *not Sent* and *not Agreed*. A button shown on *Draft* alone disappears at the retailer's step, with nobody told why.
- **The workflow did not change with this version,** so an update from 0.5.0 (the library app's 1.4.0) leaves the retailer's steps, and a claim that waits at one, as they are. An update from an earlier one does change it: on release 26.12.0 it writes the workflow as the app ships it. Send each waiting claim back to *Draft* before it, and add your steps again after.

**A state after *Sent*,** for example *Part paid*: the claim stays sent there.

1. **Document States**, **Add row**: the new state, with **Only Allow Edit For** *Purchase Manager*, who still types the credit note's number. Set **Update Field** *finished_as* and **Update Value** *Sent*, so that a claim sent before this version is marked as it moves on. A claim that was already past *Sent* when the site updated has no mark, so **Check and send** still shows on it and its statement says *Not yet sent to the supplier*. Its figures do not change: do not press its button or send it back, and take it on to *Agreed* as usual.
2. **Transitions**, **Add row**: from *Sent* to the new state, with an **Action** and the role that takes it, and from the new state to *Agreed*.
3. Add the state to the lock rule (**Retail Save Rule**, *From these workflow states on*), so that the figures stay locked.

Every step back goes to *Draft*. Who takes a step is the row's **Allowed**: change it on *Agree* or *Reopen* for a role of your own.

## Your own promotions

A promotion that no supplier pays for gets its results the same way. Make a *Promotion review* on it with *The supplier pays* set to **Nothing (our own promotion)**: the form then asks for no supplier, status or cap.

![The supplier pays set to Nothing (our own promotion), with its help text](../samples/s70_supplier_funding/screenshots/03_own_promotion.png)

*Work out* writes the same results and clashes; the funding is 0, the net cost is the discount the promotion gave, and the margin is sales less cost. It never makes a claim, however often you press. Its supplier and status are not used: the form's header and the funding list mark it **Our own promotion**, and *Work out* sets the same status, so the *Promotion results* list reads it too, with the supplier blank.

The *Promotion results* list then shows the retailer's own promotions beside the funded ones, so the team compares them in one place. *Promotions by lift* is the same list sorted by lift, the largest first; a promotion with nothing sold before reads *No sales before* there, between those that rose and those that fell.

![The Promotion results list at 1440 pixels: two funded promotions and one of the retailer's own, each with its units sold, units on the promotion, sales before tax, discount given, funding and net cost](../samples/s70_supplier_funding/screenshots/05_results_list.png)

On a promotion suppliers fund in part, a funding of your own with no items gives the whole promotion's units, sales and lift; its net cost and margin leave out what the suppliers pay, so read them beside their fundings.

## A coupon's results

The stores' tills gave out 5,000 coupons. How many came back, what did they sell and what did they cost? Make a **Coupon result** (`PP SPF Coupon Result`): the coupon, **From** and **To**. Save it and press **Work out**.

| It shows | What it is |
|---|---|
| **Sales that used it** | the sales that carry the coupon in those days, each once, however many lines it touched |
| **Sales with the coupon** | the whole of those sales before tax, less what came back on them |
| **What it took off** | as the till shows it, less the part on goods that came back. It has the tax in it where your prices do, so it is not a share of the sales above |
| **Given out** | the coupons that the tills gave out in those days. *Not counted* for a coupon that you mailed or printed |
| **Used of those given out** | how many of those were used on any day since, and their share |
| **Taken back** | how many of those were cancelled because the goods that earned them were returned |
| **Used on a canceled sale** | how many of those were spent on a sale or an order that was cancelled, or on an order that was then changed so that the coupon came off: the till does not take them again |
| **Still out** | of all this coupon's that the tills ever gave out, those not used and not taken back |
| **By store** | sales, amounts and uses at each store |

![A coupon result on a demo site after Work out: used on 4 sales, 126.50 before tax, 8.50 taken off; 7 given out, 4 of them used (57%), 1 taken back, 2 still out](../samples/s70_supplier_funding/screenshots/06_coupon_result.png)

- **Press again** while the campaign runs, or after more goods come back: an unchanged result is not written again, and *Worked out at* says when it last changed.
- **Other days, or another coupon:** add another result. Once a result is worked out, its coupon and days cannot be changed on the form.
- **A coupon that anyone may use** (no serial number) has its uses, its sales and what it took off. Nothing links a use to a coupon that was given out, so there is no share.
- **More than 10,000 sales** in the days: the answer asks for fewer days. The sales, the amounts and the uses of the weeks add up; the shares do not.
- **More than 20,000 coupons** given out in the days, or used since: the sales and the amounts are there, and the share says *Not counted*. Ask for fewer days, and soon after them.
- **An order that was changed** counts once, with what the coupon takes off the goods it has now. An order the coupon is no longer on is no use of it, and a serial number stays spent. Before release 27.1.0, changing an article for any other takes the coupon off, another size it names too.
- **A sale with two coupons** is in both coupons' results, so do not add two results together.

**A changed order's coupon rows differ by release.** Each change books the order again. Release 26.12.0 copies the rows of *Transaction Coupon* as they were, so they still name the first order's lines and amounts. From 27.1.0 the till writes them again: on the lines the coupon is on now, a size swapped for another included, with none left when the coupon came off. The order it replaces keeps its rows, without the store. So take a row only where it says what its line books (list price × units, less the line's amount). Otherwise follow the line back by `pos_invoice_item` while its rate is the same (`taken_off` in `coupons.py`). And ask which orders a later one replaced (`custom_pos_recall_reference`), or an order the coupon has left counts as a use.

**Do not count the Coupon Ledger's marks.** *Coupon Redemption Transaction* is set when a coupon is used, but a return writes its own number there to cancel the coupons that the sale gave out, and nothing clears it when a sale is cancelled. On our test bench, seven coupons given out had six marks and three uses.

## The calendar

For a calendar of the promotions, use iVendFramework's **Calendar View**, made in Desk on *Promotion Bonus Buys Master* with its start and end dates. There is nothing to build.

## Limits

- **A claim is per promotion,** over its whole dates. A monthly claim on a long promotion is a partner's version.
- **The promotion needs its dates** (*Has Effective Date*): a promotion with none has no period to claim.
- **A late return.** A return after the claim is sent does not come off the sent claim. *Work out* on the funding says what the sales give now; while the claim is still *Sent*, the buyer may reopen it, then check and send it again.
- **Two suppliers on one promotion:** each funding lists only its supplier's items, or each supplier is claimed for every unit; the claim then says who else bills them.
- **Goods back without their sale** are not taken off the claim: it says how many units the tills took back that way. A credit note made in Desk against a till day's combined Sales Invoice names no till line, and is not counted there.
- **Units on the promotion** are what the till recorded the promotion gave on each line: one row a line, its units counting the bought unit and the discounted one together (two on a line of a buy-one-get-one, read on release 26.12.0).
- **Goods the promotion leaves out** are not in the results. If an item was left out, taken off the promotion or moved out of its item group after some had sold on the offer, the claim keeps those units, because the till gave the discount on them, and the summary says how many.
- **A coupon on top of the promotion:** the line claims nothing, because what the promotion took off is not told apart from the coupon.
- **Margin** is at today's cost: each store's valuation rate when someone presses *Work out* (the till's lines carry no cost), else the item's. With no cost for a unit sold, the margin stays blank.
- **One currency:** the press does not add up a promotion whose stores keep two currencies, and says so. Give the stores of each currency a separate promotion. A coupon result shows such stores' amounts by store, each in its own currency.
- **A coupon result** has no lift and no margin, and nothing of it goes into a claim. Sales rung on iVendNext's older sale screen in Desk keep a coupon's cut for one piece, so *What it took off* reads low for them, and an order taken there keeps no coupon row, so it is not in the result.
- **What the till recorded:** an online order's promotion is in the results, not in the claim. On a buy-one-get-another deal, a return of the bought item that takes back the free item's discount is not seen, so the claim keeps that discount.

## Technical notes

- **A figure a step uses is checked at that step.** The step to *Sent* belongs to the app's role alone, and its `condition` asks for two things on the claim as it was saved before: the hidden `checked_move` names the step, and an installed app's own user saved it last. *Check and send* (`POST /spf/send`, a service and secret of its own) works the claim out, writes the figures with the mark, then takes the step; each write carries the claim's `modified`, so it never writes over someone's edit. No person is offered the step, the Administrator included. With a step the retailer added, the same press takes the claim from there ([above](#when-the-retailer-changes-the-steps)). Copy `send_claim`, `move` and `unmark` from `service/app.py` into any app whose person's step passes on a figure worked out earlier.

- **The promotion's rows, each beside its line:** `GET /api/resource/POS Invoice` with `fields` from both tables: the row's `store`, `item_code`, `item_row_reference`, `quantity` and `discount_amount` (`Transaction Promotion Bonus Buys Detail`), the line's `idx`, `item_code`, `qty`, `rate`, `price_list_rate`, `custom_mpos_typed_rate` and `pricing_rules` (`POS Invoice Item`), and `` count(`tabPOS Invoice`.name) as n ``, with `group_by` all but the count. A row is paired with every line of its sale, so keep the pairs where `item_row_reference` is the line's `idx`. The row keeps its amounts as text. Filter by the parent's `docstatus` 1, `is_return` 0 (a return copies its sale's rows), dates and `transaction_mode` not *Delivery* or *Quotation*, and by `["Transaction Promotion Bonus Buys Detail", "promotion_name", "=", <promotion>]`.
- **The promotion's own price:** the line's list price (or a lower price typed at the till) less its `rate`, times its `qty`, is the row's `discount_amount` to a cent a unit. The staff rate leaves no mark on the line, so this sum is the test.
- **Orders:** a delivery is a POS Invoice with `transaction_mode` *Delivery*. A changed order is a new one whose `custom_pos_recall_reference` names the order it replaced; both stay submitted. A cancelled order has a return in mode *Order* against it. The Sales Invoice that a delivery makes is not `is_consolidated`: its lines name a `sales_order`, which the till's order holds in `custom_sale_order_reference_number`.
- **The returns:** the till's returns since the promotion began with their lines (`return_against`, the line's `pos_invoice_item`, `qty`), then, for the sales they return, the sold lines (`idx`, `qty`) and the promotion's rows (`item_row_reference` is the line's `idx`).
- **Goods back without their sale** are lines below 0 on a till sale that is no return (`is_return` 0, `qty` < 0), at the promotion's stores in its days.
- **The results:** the funded items' lines on POS Invoice and on Sales Invoice with `is_consolidated` 0 (a till's day close copies the till's sales into a separate invoice), added up by item and store (`sum(qty)`, `sum(stock_qty)` for the cost, `sum(base_net_amount)`, `group_by` the line's `item_code` and `warehouse`) and counted (`count(distinct name)`), at the promotion's stores, returns included, as they reduce the sum. The till's lines carry no cost (`incoming_rate` is 0 on a POS Invoice), and v16 refuses an expression inside a sum, so the cost is the store's *Bin* `valuation_rate` (else the Item's) times the units.
- **The claim and the results count different goods:** the promotion's own rows are read for every item on it, the sale lines for those it does not leave out (`table_promotion_exclusion_list`, *Item* and *Item Group* rows; `offer.goods_of`). One list for both lowers a claim whose item was left out late.
- **The clashes:** every active promotion, with its buy and get rows and its stores, through the promotion's list with each table's fields.
- **A coupon's uses:** `GET /api/resource/POS Invoice` with the sale's own `name`, `posting_date`, `transaction_mode`, `custom_pos_recall_reference` and `base_net_total`, the coupon row's `store` and `serial_number`, and `` sum(`tabTransaction Coupon`.discount_amount) as cut ``, with `group_by` all but the sum: one line for each sale and serial number, so the sale's total is never multiplied by its rows. The row keeps the amount as text with a point, whatever the site's number format, and the sum adds it up. Filter by `["Transaction Coupon", "coupon_name", "=", <the coupon record's name, not the code typed>]` and as above for submitted sales that are not returns, deliveries or quotations.
- **A changed order's coupon rows are the first order's.** The till copies them as they were: 20.00 on two units still says 20.00 when the order has four, and a row still names a line that was dropped. The lines name the ones they were copied from (`pos_invoice_item`), so `coupons.taken_off` goes back to the first order for the cut a unit, and multiplies it by the units the order has now, less those returned.
- **The coupons given out:** `Coupon Detail` rows through the sale's list (`coupon`, `serial_number`), and *Coupon Ledger* for the marks (`coupon_code` is the coupon record, `coupon_redemption_transaction` the mark).
- **The check before the first day** (`offer.py`): the item prices of each store's price list (*Selling Price List* on the store, else the one its till sold from), with `customer`, `supplier` and `batch_no` *not set*, `packing_unit` and the dates; the units of a year ago with the sums above, and the orders changed or cancelled up to 90 days later. The rate of tax is the roundest one that the lines' `base_net_amount` and `base_amount` allow, because each line is rounded to the cent: 173.91 before tax in 200.00 is 15%.
- **A long list** of items or sales is cut by the bytes it takes in the address (2,500 to a read, less the list of stores beside it; a quote takes three), so each address stays under 4 KB.
- **The sales of some days** are asked for with one `between` on `posting_date`. With `>=` and `<=` the site's database uses its index for the first alone, and a week of a year ago reads every sale since.
- **What it sends outside:** nothing to anyone else. The service reads the site as the app's user, as totals by store and item (for a coupon result, the sales that used the coupon one by one), with the item prices that are for everyone, and writes the app's funding, claim and coupon result records. It receives how many customers used a promotion, counted by the site, and never who they are; the one account it reads by name is a store's walk-in account (*Cash Customer* on the Warehouse), to leave it out.
