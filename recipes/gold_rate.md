# Gold-rate pricing

Price gold items from the day's gold rate, for that day only, and refuse a gold line at any other price. Sample: [S91](../samples/s91_gold_rate/README.md). The extension point: the [check before payment](../contracts/pages/partner_check.md), at an address and as a certified module.

Two patterns here are worth copying for other apps: writing *Item Price* rows so that no till ever meets a gap, and a rule that also holds on an offline till.

**Who needs a licence** for *Gold-rate pricing*: a Desk user for each person who types the rate. The app itself needs none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## A gold rate

One record a day, named by its day, so iVendNext refuses a second. It has a row for each purity with its rate per gram.

A person never confirms a figure the service has not seen. The service writes on each row the purity and the rate it checked, at permission level 1, where only the app's role writes. The condition on **Confirm** compares them with what the row says now, and the number of rows with the number checked. A figure changed after the check takes **Confirm** away at that same save, with no wait for the service. **Compare the figures, never who saved the record last:** a retailer who adds a step of their own before *Confirmed* saves the record under their own name.

The service leaves a rate out of the check when it is blank or 0, when its purity is on two rows, when it is more than one twentieth away from the last confirmed rate, or when it is the purity's first and there is no last one. A person can pass those last two with a tick, after the record has named the figure. The tick passes no other figure, and the service takes it off at every check.

**A first figure needs a check of its own.** A comparison with the last one says nothing on the first day, nor for a purity added later, and that is when a slip is likeliest. So the record says what one real item would cost at the rate: 87.50 for a coin that costs 740.00 is seen at once. Where another purity had a rate on an earlier day, the first one is held against it by the karats in their names, and one in line with it needs no tick.

**Hold a correction against the last rate before that day,** never against the figure being corrected. Otherwise putting a slip right looks like a far change, and the slip stands until somebody finds the tick.

**Correct** on today's rate leaves the prices as they are until the corrected rate is confirmed: gold goes on selling. **Correct** on a later day's rate ends the prices written for that day.

### Change the steps

The retailer may add steps on either side of *Confirmed*. The service never lists the states it knows. A rate is in force in *Confirmed*, and in any state after it that is not *Draft*, by the mark the workflow writes (`confirmed_as`): give a state added after *Confirmed* the same *Update Field* and *Update Value*. A step added before *Confirmed* takes a copy of **Confirm**'s condition, or a rate can be sent on before it is checked. More: [Approvals](approvals.md).

## A gold purity

The name of a purity the retailer sells: 24K, 22K, 18K. An item names one.

## The settings

The price lists to write, and the rounding. The first list's currency is the app's: a list in another currency is named and not written, because a making charge has no currency of its own.

## Price rows that never leave a gap

An *Item Price* for one day has that day as its start and its end. iVendNext takes, among the rows in force, the one that starts last, so on its day your row comes before an old one with no dates.

1. **Write the day's price first.** iVendNext refuses two rows of one item, list and unit that start on one day, and does not look at the end. So take over a row that already starts that day.
2. **Read it back.**
3. **Only then end the rows it replaces.** Move both dates to a past day no other row starts on. ⚠ Do not delete a price row: a till that is offline does not see a deletion, and keeps the row.
4. **End nothing for an item you have not priced.**

Also:

- **Write a row for each unit the item sells in.** On a list ticked *Price Not UOM Dependent*, a box with no price of its own rings at the price of one piece.
- **Set *Packing Unit* to 0** on a row you take over, or the price holds only for whole packs.
- **Use yesterday's row again** for today, so that the table does not grow by a row a day.
- **Save through `bulk_update`,** 25 rows a call: its answer holds none of the retailer's records. ⚠ It answers 200 to a refusal: read `failed_docs`. On release 26.12.0 a new row can only be made by the record API; from release 27.1.0 [`insert_many`](../contracts/pages/one_figure.md#a-record-made-its-name-back) makes one too, and answers its name alone.
- **Read only the rows you may change.** Ask for *customer*, *supplier* and *batch* not set, and filter by your own field on the item in the same read (`item_code.<your field>` `is` `set`).
- ⚠ **iVendNext writes price rows too.** With *Auto insert Item Price if missing* on in Stock Settings, as it is on a new site, an order or a layaway plan for a customer with a price list of their own leaves a row there, with no end date. Show it to the retailer. Do not end it: another store may sell from that list.

Measured on a test bench, 2,000 items on three lists: the first morning, 6,007 new rows, took 99 seconds; a second rate the same day took 46.

## At Pay, two checks

**The check at an address** compares a gold line's price before its discounts with the price the site holds for today, read back after the write. It answers from what it kept, so it never waits for the retailer's site. Its down answer is *allow and flag*. When the site refuses the app's key, or a right it needs, no pass can read the next day's rate: note it beside the prices you kept, and answer 403 for a sale with gold on it until a pass goes through. Say *there is no gold rate today* only of a day whose rates a pass has read.

- **The price before the discounts is the rate plus the discount over the quantity.** Do not use the line's amount: with a coupon it can be a cent or three off rate × quantity.
- **Every sentence is 1 to 140 plain characters.** The till throws away the whole answer over one text outside that, and the down answer applies. Name the item by its name where the sentence then fits, else by its code, and take out `<` and `>`.
- **Say what to do next.** A parked sale, a quotation or a changed order carries an earlier day's price: the cashier rings the item again.
- **A gold line that comes back without its sale is refused;** a return against its sale is never judged.
- **Ignore a key you do not know.** A later release sends more about an exchange and a changed order.

**The check module** refuses a line with no price at all, on a connected till and on an offline one. No price means four marks at nothing: `rate_minor`, `discount_minor`, `is_free_item` and `promo_qty_milli`. A promotion's free article, a pricing rule's free row and a full discount still ring.

- It is written from the [Wasm kit](../tools/wasm_kit/README.md)'s template: one file, `module/src/point.rs`. It is sent no item name.
- **We certify it.** The manifest then carries it in `extension_modules`, and a service of transport `wasm` runs it ([installing a manifest](../contracts/pages/package_install.md#11-a-certified-module-in-a-package)).
- **Give the module a `partner_name` of your app's own.** iVendNext takes one module for each partner name at an extension point.
- **A module's version is used once on a site.** On release 26.12.0 the app installs again after an uninstall only with a higher version and a new build: tell the retailer. From release 27.1.0 the same version installs again.
- **It is not asked about a sale that also pays money back.** Its down answer applies there: *ask*, or every exchange would have to be rung as two sales.
- Its step limit is enough for about 300 lines. Beyond that the down answer applies.
- **Give the check at the address the lower `sequence`,** so that a connected till shows its sentence and not the module's.

⚠ **Both checks arrive switched on at every till.** From the install on, a line with no price is refused in every store. Say so before the install, not after.

## Limits

- One rate a day for every store, in one currency; one weight and one making charge an item; one tax for the piece.
- The day is the site's day. A store that is open past the site's midnight sells gold then only if the next day's rate is already confirmed.
- With no rate confirmed there is no price: when the service does not run in the morning, the retailer loads that day's prices with Data Import. The service takes those rows over when it is back.
- **Stopping:** the app ends every other gold price on its lists, one that starts tomorrow too. So the retailer empties the price lists first and waits two minutes, then gives each gold item a price from tomorrow with no end date, and uninstalls after the day's last sale. If your app keeps rows in order, write its leaving step this way round, and test it.
- A price for one customer or one batch is counted on the day's record and never changed. The check at Pay refuses it.
- A price that a cashier types on a gold line is refused. A discount is not judged.

## Make it your own

The prefix is a setting (`GLD_PREFIX`); `tools/manifest/rename.py` makes your copy. Build your own check module and have it certified: a site takes one module's bytes once, so ours cannot run beside yours.
