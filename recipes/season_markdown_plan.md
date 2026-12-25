# Season markdown plan

End a season in steps, and see what each step is worth before it starts. Sample: [S95](../samples/s95_season_markdown_plan/README.md).

A plan holds stores, up to four steps (a first day and a percentage) and up to 300 lines. This recipe says how each figure is made, how to work out the price a till will charge, and what a promotion needs when your app makes one.

**Who needs a licence** for *Season markdown plan*: the app itself needs none. Its people: a Desk user for each person who makes or reads a plan. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Read everything at one press, by named fields, and write only your own record. A form runs none of your code, so the figures change at a press.
2. Read the units on hand less what tills have sold and not posted. Where sales are posted when the day is closed, the stock record shows the morning's stock until then.
3. Count sales from the stock ledger. An order, its change and its delivery are three documents and one sale.
4. Take each store's own price list, and each step's own first day.
5. Round the price as the site rounds, never the discount.
6. Say what is wrong as what to do, at every press, while it can still be mended.

<a id="the-figures"></a>
## The figures

Each is for the plan's stores. For a style it adds up its sizes.

| Figure | How it is made |
|---|---|
| On hand | the stock record's units, less what tills have sold and not posted |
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

*Stock Projected Quantity* shows it as *Reserved for POS Transactions*, one item at a time. For many items read it yourself, added up by item and store, in three reads of POS Invoice (`Site.unposted`):

- submitted sales with no `consolidated_invoice` and no `custom_consolidated_credit_note`, whose `transaction_mode` is not *Delivery*, leaving out lines whose own mode is *Order*;
- the parts of the sets on those sales, from their *Packed Item* rows (`qty`);
- lines of mode *FulFillment* on sales that have one, neither delivered nor returned: goods paid for and not handed over.

<a id="tax"></a>
## The tax in a price

Take it out before you set a price against a cost, or leave the figure empty. `tax_in` works from settings alone: the store's own template, the item's own rate, its groups' up the tree, and the warehouse's default. Where two answers are possible it gives none. A site where no till of the plan's stores has tax in its prices needs none of these reads.

<a id="a-step-at-the-tills"></a>
## A step at the tills

This sample sets up nothing at the tills. If your app does, use iVendNext's own promotion, *Promotion Bonus Buys Master*, through the record API. It names its stores and its dates, a till that is offline changes price by the dates it holds, and one save takes it back.

- **The right:** a `role_rights` entry with `read`, `create` and `write` on *Promotion Bonus Buys Master* for your app's own role. The retailer reads it at the install. Your app can then change any promotion of the site: give yours an id with a start of your own, and write no other.
- **The record,** as our test bench took it. A `POST` to `/api/resource/Promotion Bonus Buys Master`:

  ```json
  {"id": "ACME-0012-S1", "description": "Winter outerwear: step 1, 30% off", "active": 1, "sequence_number": 8700,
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

  - `table_applicability` takes **seven** rows, one for each day of the week, each with `enabled` 1. A day that is not enabled has no markdown.
  - `table_get_items` takes one row for each item **and each unit it is sold in**, each with its own percentage in `discount`. A till matches the unit by name: a row in the stock unit misses a six-pack. A style cannot be named; name its sizes.
  - `table_applicable_source` takes one row for each store.
- ⚠ **Send both dates with every save that touches one.** A save with `end_date` alone is refused with HTTP 500, because iVendNext compares the text you sent with the date it holds.
- **Each step ends the day before the next one starts.** Both days are included.
- **Change a running plan one save at a time, in an order that leaves no day without a step.** Make a step longer before you start the next one later, and untick last. If a save fails half way, every day must still charge a step that somebody approved.
- **The till gives a unit one offer:** the one with the lowest `sequence_number` that the sale meets. An offer that nobody ordered has 9999.

## Limits to tell the customer

- A plan's figures are as fresh as its last **Work out**, or last night.
- Goods sold by weight or length take no markdown: a till's offers count whole units.

## Technical notes

- **Size.** 300 styles in six sizes at 40 stores (1,800 items, 72,000 stock records, 144,000 rows of the stock ledger): a press took 2.5 seconds on our test bench, its save included, and the form opened in a quarter of a second.
- **Names in batches.** A site refuses a request line over 4,094 bytes, so names are cut by their length in the address, at most 100 a read.
- **The order of a table.** A site keeps the number each row came with. To move the rows, send each with its new `idx`.
- **A save refuses a newer one.** The service sends the plan's `modified`, so what a person saved meanwhile stands, and the press says to press again.
- **A schedule that saves a record somebody is typing in makes her next save fail.** The pass leaves a plan alone until the night after it was made, and never saves the same sentence twice.
- **A plan too large for a press** is marked, and the next pass works it out.

### What was proven where

Proven on our test bench on 2026-12-25, on the code of release 26.12.0: the two worked examples in `tests/test_sums.py` on real stores, stock and price lists, with tax in the prices and with tax added; a sale rung at a till, before and after its day was closed; a planner and a store manager limited to one store; 300 lines pasted, saved and worked out in the form.

The till's price was compared with the plan's for 27 items under three rounding methods, with tax in the price and added to it, and again on a till cut off from the network. The section *A step at the tills* was run there too: the save, the two dates, a till online and offline, and four changes of a running plan stopped after each save.
