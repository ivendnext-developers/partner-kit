# Season markdown plan

End a season in steps: see what each step is worth, put it on the tills when somebody approves it, and see what each step sold. Sample: [S95](../samples/s95_season_markdown_plan/README.md).

A plan holds stores, up to four steps (a first day and a percentage) and up to 300 lines. This recipe says how each figure is made, how to work out the price a till will charge, how an approved plan becomes promotions, and how to read back what each promotion sold.

**Who needs a licence** for *Season markdown plan*: the app itself needs none. Its people: a Desk user for each person who makes, approves or reads a plan. A store reads its notice by e-mail. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Read everything at one press, by named fields, and write only your own record. A form runs none of your code, so the figures change at a press.
2. Read the units on hand less what tills have sold and not posted, and less what is paid for and not collected. Where sales are posted when the day is closed, the stock record shows the morning's stock until then.
3. Count sales from the stock ledger. An order, its change and its delivery are three documents and one sale.
4. Take each store's own price list, and each step's own first day.
5. Round the price as the site rounds, never the discount.
6. Say what is wrong as what to do, at every press, while it can still be mended.
7. At the yes, freeze the plan. Set up the tills, tell the stores and count the results from that copy, never from the tables a person edits.
8. Set every step up at once, each with its own dates, so nothing has to happen on a step's day.

<a id="the-figures"></a>
## The figures

Each is for the plan's stores. For a style it adds up its sizes.

| Figure | How it is made |
|---|---|
| On hand | the stock record's units, less what tills have sold in the last 14 days and not posted, and less what was sold at a till and waits to be collected. Units on an order that is not handed over yet still count |
| Stock at cost | on hand × each store's own valuation rate |
| Ticket price | the item's general price in force today on each store's list, for one unit |
| Sold | units that left these stores by a sale, from *Sales counted from* to yesterday, less what came back into their stock. Goods brought back into a returns warehouse stay counted as sold |
| Sold through | sold ÷ (sold + on hand) |
| A week | sold in the last four whole weeks ÷ 4. A week starts on the site's *First Day of the Week* |
| Weeks of stock | on hand ÷ a week. Read it beside *Weeks left to the last day* |
| At a step's prices | on hand × the till price at that step. It is what today's stock would bring if every unit sold at that step, and no forecast |
| Taken off | stock at ticket prices, less the line above |
| Against cost | the stock at the step's prices, without tax, less the stock at cost |
| Below cost | lines with a size in stock whose price at the step, without tax, is under the store's cost or under the last purchase price |

A percentage always comes off the ticket price: 30, then 50, is half the ticket price at step 2.

**A price saved to start later counts from its day.** A step is priced on its first day, and a step under way is priced as it is today. A price that changes inside a step is listed under that step, with what the till will charge.

<a id="the-tills-price"></a>
## The till's price, to the cent

A till takes the percentage off the item's price in the unit it is sold in, and rounds **the price**. $19.99 at 50% is $10.00, not $9.99. $19.95 at 50% is $9.98, not $9.97.

Where a price ends in exactly half a cent, the site's *Rounding Method* decides: $24.85 at 50% is $12.43 on two of the three methods and $12.42 on *Banker's Rounding*. `rounded` in `mdp.py` does all three, in the same floating point as the site. Copy it whole: a decimal library gives another cent now and then.

<a id="on-hand"></a>
## What tills have sold and not posted

*Stock Projected Quantity* shows it as *Reserved for POS Transactions*, one item at a time. For many items read it yourself. Copy `held_by_tills` from `service/retailer.py`: four reads of POS Invoice, the same in S35, S73, S74 and S95. Make them for each batch of items, and take each `qty` off Bin's `actual_qty` by item and warehouse. Till orders are not in them: for what is free to sell, take off Bin's `reserved_qty` too.

- **Sold and not posted:** the lines of submitted sales with no `consolidated_invoice` and no `custom_consolidated_credit_note`, whose `transaction_mode` is not *Delivery*. Leave out lines whose own mode is *Order*.
- **Paid for and not collected:** lines of mode *FulFillment* on sales that have a `consolidated_invoice`, neither delivered nor returned.
- **The parts of sets, in both ways,** from the sale's *Packed Item* rows (`qty`). A part's row does not say how its set was sold, so match it to its line: `parent_detail_docname` is the line's `name`.

Copy `NOT_BOOKED`, `NOT_BOOKED_DAYS` and `TILL_BATCH` with it, and `till_rows`, beside its call in `Site.shelf`. It looks for sales not posted in the last 14 days alone, and for goods not collected however old. Without it, a chain with a long history waits longer: these reads look at every sale an item ever had. For the same reason ask for at most 25 items in one read. A till counts a sale not posted however old, so a day left open for longer than 14 days reads as stock here: close it. Goods sold at one store and sent from another (`target_warehouse` on the line and on a set's parts) are taken off the store they leave until they are handed over. A till's own figure takes them off the store that sold them.

<a id="tax"></a>
## The tax in a price

Take it out before you set a price against a cost, or leave the figure empty. `tax_in` works from settings alone: the store's own template, the item's own rate, its groups' up the tree, and the warehouse's default. Where two answers are possible it gives none. A site where no till of the plan's stores has tax in its prices needs none of these reads.

<a id="a-step-at-the-tills"></a>
## A step at the tills

A step is iVendNext's own promotion, *Promotion Bonus Buys Master*, saved through the record API. It names its stores and its dates, a till that is offline changes price by the dates it holds, and one save takes it back. The ticket price does not change, so tell each store what to sign.

- **The right:** a `role_rights` entry with `read`, `create` and `write` on *Promotion Bonus Buys Master* for your app's own role. The retailer reads it at the install. Your app can then change any promotion of the site: give yours an id with a start of your own, and write no other.
- **The record,** as our test bench took it. A `POST` to `/api/resource/Promotion Bonus Buys Master`:

  ```json
  {"id": "ACME-0012-S1", "description": "Winter outerwear: 30% off", "active": 1, "sequence_number": 8700,
   "promotion_type": "Bonus Buys", "discount_type": "Percent", "discount_percent": 0,
   "has_valid_date": 1, "start_date": "2027-01-04", "end_date": "2027-01-17",
   "apply_on_item_scan": 1, "can_repeat_in_transaction": 1, "exclude_discounted_items": 1, "lowest_value": 0,
   "minimum_quantity": 1, "minimum_bill_amount": 0, "buy_optional_count": 1, "get_optional_count": 1,
   "table_applicable_source": [{"source_type": "Warehouse", "source": "Duluth - AF"}],
   "table_applicability": [{"day": "Sunday", "enabled": 1, "start_time": "00:00:00", "end_time": "23:59:59"}],
   "table_buy_items": [{"source_type": "", "source_key": "", "quantity": 1, "is_mandatory": 0, "discount_type": "Percent", "discount": 0}],
   "table_get_items": [{"source_type": "Item", "source_type_internal": "Item", "source_key": "VEST-S", "uom": "Nos", "quantity": 1,
                        "is_mandatory": 0, "discount_type": "Percent", "discount": 30}]}
  ```

  - `description` is read from release 27.1.0 by a cashier, on the item's card, and by a shopper on a price checker: say what is off, never your own step number. Where the lines differ, say both ends: *30% to 40% off*.
  - `table_applicability` takes **seven** rows, one for each day of the week, each with `enabled` 1. A day that is not enabled has no markdown.
  - `table_get_items` takes one row for each item **and each unit it is sold in**, each with its own percentage in `discount`. A till matches the unit by name: a row in the stock unit misses a six-pack. A style cannot be named; name its sizes.
  - `table_applicable_source` takes one row for each store.
  - Keep a promotion to about 500 rows. It saves in half a second with 40 stores on it.
- ⚠ **Send both dates with every save that touches one.** A save with `end_date` alone is refused with HTTP 500, because iVendNext compares the text you sent with the date it holds.
- **Each step ends the day before the next one starts.** Both days are included.
- **Change a running plan one save at a time, in an order that leaves no day without a step.** Make a step longer before you start the next one later, and untick last. If a save fails half way, every day must still charge a step that somebody approved. `in_order` in `offers.py` finds the order.
- **The till gives a unit one offer:** the one with the lowest `sequence_number` that the sale meets. An offer that nobody ordered has 9999. The chain can order its offers in *Promotion Bonus Buys Hierarchy*, which writes those numbers: send the number the promotion has, never your first one again.
- **An offer ordered before yours that uses a marked-down item as the item to buy** takes it: in that sale the till charges the ticket price for it.
- **Compare what stands with what was approved.** Somebody may edit a promotion by hand. `stands` reads one back into the shape `wanted` makes, and `same` compares them. One cheap read of `name` and `modified` tells whether anything was saved since the last compare.

<a id="the-yes"></a>
## The yes, in a workflow the retailer can change

The sample's workflow has five states. The service never asks for a state by its name: the workflow writes a hidden field, `stage`, at *Approved* and at *Stopped*, and clears it at *Draft* (`update_field`). A state the retailer adds before or after these changes nothing in what the service knows. `tests/test_retailer_steps.py` is the test.

- ***Send for approval* is a button of the app,** not a step a person takes. It works the plan out, says at once what stands in the way, and only then takes the step to the approver. The step's condition lets the app's own user alone take it, on release 26.12.0 and later.
- ***Approve* is offered only on a plan that was checked.** The service also keeps a mark of what a person typed when it checked. If the plan is another one at the yes, it is not set up, and its approver is told.

<a id="what-a-step-sold"></a>
## What a step sold

Ask for at most 25 items in one read here too: at a chain with a long history a hundred can take longer than your service waits.

![A plan that was stopped on its first day, on a demo site: 11 units sold in step 1, 402.80 of sales and 218.70 of discount, and 255 units left, by store](../samples/s95_season_markdown_plan/screenshots/02_results.png)

Each sale keeps a row in `custom_promotions` for each line a promotion priced. One list read of POS Invoice joins those rows with the sale's lines, added up by promotion, item and store (`Site.rung`):

- Keep the pairs where `item_row_reference` is the line's `idx`: a row stands beside every line of its sale.
- Take the units and the sales from **the line**. A till that sells more than 30 units on one line prices them all and writes 30 on the row. The row's `discount_amount` is right.
- Leave out returns, because a return copies its sale's rows; and *Delivery*, because the order was the sale.
- An order that was changed or canceled is still there. Take out the ones that a later order names in `custom_pos_recall_reference`, and the ones with a return in mode *Order*.

## Limits to tell the customer

- **Units on an order still count as on hand** until the order is handed over, though they are promised. The results show them as sold in the step and among what is left.
- **Goods brought back without their sale.** On release 26.12.0 they are refunded at the full ticket price, even while a step runs: ask for the receipt. From release 27.1.0 the till offers what the store sells them for today, the step included. *Ticket price instead*, on the line, pays the ticket price, and the manager is told.
- **A sale rung on a till that has not been in touch since the yes** is charged the old price. When that till connects, the sale waits for a manager.
- **A till that was replaced stays enrolled for good** in *Retail Device Trust*, with the day of its last contact. Count the tills in touch without those not seen for 30 days (`in_touch` in `service/retailer.py`), and look again every 15 minutes: a store that was closed for a season comes back.
- **Where the site refuses a sale below cost** (**Selling Settings**, *Validate selling price for Item against purchase or valuation rate*), a till refuses a step that goes under the last purchase price. A price between that and the stock's cost is refused too where sales are posted at once. Where they are posted when the day is closed, the sale goes through and the day does not close. The plan names the lines before anybody approves.
- **In one sale, a till applies a promotion 30 times.** A line it has reached is priced whole, however many units it has. A line it has not reached by then stays at the ticket price: 61 coats and one vest of the same step left the vest at its ticket price on our test bench, whichever was scanned first. Another promotion on the same goods can take a line of 31. The store's notice says to look at every price in such a sale, and to ring the goods as two sales if one is wrong.
- **A step changes at midnight on the site's clock.** A store in another time zone changes at another hour of its own evening or morning.
- **A customer with a price list of their own** gets the step's percentage off their own price.
- **A larger plan makes a till slower.** With four steps of 1,800 sizes each, pricing a basket of three lines took 0.4 to 0.5 seconds on our test bench in place of 0.05, and one of 21 lines 1.4 to 1.7 in place of 0.1.
- A plan's figures are as fresh as its last **Work out**, or last night.
- Goods sold by weight or length take no markdown: a till's offers count whole units.

## Technical notes

- **Size.** 300 styles in six sizes at 40 stores (1,800 items, 72,000 stock records, 144,000 rows of the stock ledger): a press took 2.5 seconds on our test bench, its save included, and the form opened in a quarter of a second.
- **Names in batches.** A site refuses a request line over 4,094 bytes, so names are cut by their length in the address, at most 100 a read.
- **The order of a table.** A site keeps the number each row came with. To move the rows, send each with its new `idx`.
- **A save refuses a newer one.** The service sends the plan's `modified`, so what a person saved meanwhile stands, and the press says to press again.
- **A schedule that saves a record somebody is typing in makes her next save fail.** The pass leaves a plan alone until the night after it was made, and never saves the same sentence twice.
- **A plan too large for a press** is marked, and the next pass works it out. A press also stops waiting for a read that is not back in time (`Tenant.until`), because Desk waits 10 seconds and then shows no answer. On our test bench with a million till sales, every press on a draft of 1, 50 or 300 items had an answer within 7 seconds, some that the plan was being worked out, and the pass then worked them all out in half a minute.
- **Keep connections open.** A press makes over a hundred reads, and the site may be an ocean away from your service. `Tenant._once` keeps up to eight. A save always has a connection of its own, so it is never sent twice.
- **Mail and the bell are two notifications.** On a site with no outgoing e-mail account, one notification that does both loses the bell too. Make two. To split one that is installed already, give both halves new names: an update can change neither the channel nor `send_system_notification` of the old record, and switches it off when the new version does not name it.
- **A store is told once.** A notice keeps a mark of its dates, its prices and the other offers. The night's pass makes a new one only where a mark differs, and a step that is over is no difference.

### What was proven where

Proven on our test bench on 2026-12-25, on the code of release 26.12.0: the two worked examples in `tests/test_sums.py` on real stores, stock and price lists, with tax in the prices and with tax added; a sale rung at a till, before and after its day was closed; a planner and a store manager limited to one store; 300 lines pasted, saved and worked out in the form.

The till's price was compared with the plan's for 27 items under three rounding methods, with tax in the price and added to it, and again on a till cut off from the network.

From the yes on, also on 2026-12-25: a plan of three steps set up, changed while it ran, edited by hand and put right, its promotions put in another order by the chain, stopped, and ended with its results, with sales rung online and offline, one line of 31 units, a return, a transfer and a write-off; 300 styles in six sizes at 40 stores set up in 17 seconds, 40 notices with it; a store manager limited to one store.
