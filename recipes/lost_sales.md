# Lost sales report

When an item is out of stock, the cashier taps **Not today** on the till's out-of-stock sheet, and the till saves the item a customer asked for and left without. This recipe adds those taps up: by store, week and item, beside the stock each store has today, one record per line, so a store manager limited to their store sees only their store's lines. **Reference implementation:** `samples/s74_lost_sales/`.

**Doors it uses:**

- a Desk button (the Desk action extension point, a published way to add a button to a Desk record);
- a hosted service that also runs on a schedule;
- the counts that the record API works out, with a child table's field in the same read;
- a manifest (a file of data, not code, that adds record types and settings to the retailer's iVendNext) with the app's three record types, one report and the reads the app's role needs.

It adds nothing to the till: the till already saves every tap.

![The till's out-of-stock sheet: Keep it for a quote or a plan, and Not today](../samples/s74_lost_sales/screenshots/01_not_today.png)

**Who meets it:** a buyer, once a week (four taps); a store manager, who opens the report filtered by their store.

**Who needs a licence** for *Lost sales report*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the role *PP LSR Integration*, a separate user for the app, and the button, and gives the app's role its reads.
2. **Switch the service and the button on** on the app's card.
3. **Give Stock User** to the buyers and store managers, with Stock Manager beside it where the retailer wants it: on a site made new, *Stock Manager* alone cannot choose a store. A store manager who should see only their store's lines gets a user permission on that store (Warehouse).
4. **Make a run** (*Lost sales*, *Add Lost sales*, *Save*) and press **Work out lost sales**.

![A run that is Done: To named as a day this week and taken on to the week's last day, From filled in by the first press, two stores worked out](../samples/s74_lost_sales/screenshots/03_run.png)

The pictures come from the published app, which installs under its own prefix (*IVENDNEXT LSR*); the sample installs as *PP LSR*.

## The run

A *PP LSR Run* (*Lost sales* in Desk) has *From* and *To*, and the *Stores*. All three may be left blank: the first press fills in the last four whole weeks and every store, so later presses and the pass work the same period and stores.

- **A store** is a warehouse marked a retail store, or one an enabled POS Profile sells from (the mark is not set on every site). Disabled warehouses and groups are not stores.
- **The week** starts on the site's *First Day of the Week* (System Settings), Sunday when it is not set. The last four whole weeks end on the last day before this week's first day.
- **Status** is the service's: *Draft* until the first press, *Working* while stores are left, *Done* when every store is worked out. No workflow moves it, and the form never lets anyone set it.
- **Stores worked out** is the run's place. A press works out one store after another while its time lasts, then says how many are left. A pass every 15 minutes carries on every run still *Working*. A press holds its run for its own few seconds and the pass holds a run while it works, so neither works a run the other holds. A pass that cannot read what it needs says why on the run's *What happened*.
- **A run that is Done** is not worked out again: a press says to make a new run. The report keeps each store and week's latest count, whatever run made it.
- **Whole weeks:** a *From* or *To* in mid-week is taken to its week's first or last day, so a run never writes part of a week over another run's whole week. Once a run leaves *Draft*, the form shows its dates and stores read-only (`read_only_depends_on`); Desk's report view of the runs and the record API do not lock them, and every press reads the run's dates again.
- **Each retailer its share:** the pass gives every connected retailer an equal share of the time left, so one large run never leaves another retailer's runs waiting a whole pass.

The run's store table sets *Ignore User Permissions* on its store, so a run that names several stores opens for anyone allowed to read runs.

## The lines

Each *PP LSR Line* is its own record, one per store, week and item: the run, the store, the week (its first day), the item with its name and group, **Times asked**, **Of which, no sale open**, **On hand now**, **On order**, **Requested** and **None here** (on hand 0 or less). Its store link does not ignore user permissions, so the list and the report *Lost sales by store and week* show a store-fenced user only their store's lines. Lines in a child table of the run would show every store to anyone who opens the run.

Before a store is worked out, every line of that store in the run's weeks is deleted, whatever run made it. Each store, week and item is therefore read once, with the latest run's count: the store manager's report, filtered by their store, reads each week once, and its *Run* column says which run counted it. A press cut short in the middle of a store never counts it twice: the next press or pass works the store out again from its start. A Stock Manager may delete a wrong run and its lines.

![The report filtered to one item: asked for twice at a store with none, once at a store with 24 on hand](../samples/s74_lost_sales/screenshots/05_by_item.png)

## Limits

- **Taps, not units:** the till saves one row per tap with no quantity.
- **Stock is today's,** not the week's. *On hand now* is what the store could still sell: the stock record less its `reserved_stock` and less what `held_by_tills` reads ([the recipe](call_centre_orders.md) says what is in it, and where a till counts otherwise: goods sent from another store), so an item that sold out this morning reads 0 at a company that posts its till sales at the day's close. A sale not booked yet is looked for in the last 14 days alone: in every sale ever rung, a best-seller's read took over 30 seconds among a million sales, and the run never ended.
- **A quote converted in several passes** puts its taps on each sale made from it.
- **A site whose POS days have no lost-sale table** counts the taps on sales only, and the run says so.

## Technical notes

- **One grouped read per record type and store** (see [bulk reads](bulk_reads.md) §1–2): `GET /api/resource/POS Invoice` with `fields` ``["posting_date", "custom_lost_sale.item_code as item_code", "count(`tabLost Sale`.name) as taps"]``, `group_by` `posting_date, item_code`, and `filters` `docstatus` 1, `pos_profile` in the store's POS Profiles (a disabled one too), `posting_date` between From and To, `["Lost Sale", "item_code", "is", "set"]` (only sales with a tap), `is_return` 0 (a return copies its sale's rows) and `transaction_mode` in *Sale* and *Order*. The same read of `POS Opening Entry`, without the return and mode filters, gives the taps with no sale open. The child table is joined, so counting its rows' names counts the taps. The record API refuses `count(*)` with HTTP 417.
- **A missing table:** naming `custom_lost_sale` on a POS Opening Entry that lacks it is refused with HTTP 417. The app then counts the sales only and says so on the run.
- **Then, for the items asked only:** `Item` (`item_name`, `item_group`) and `Bin` (`actual_qty`, `ordered_qty`, `indented_qty`, filtered by the store's warehouse), each in chunks that keep the request line short.
- **Writes:** each line is `POST /api/resource/PP LSR Line`; the lines the store had in the run's weeks (`store` and `week` between the run's first and last week) are each `DELETE /api/resource/PP LSR Line/<name>`; the run's place is a `PUT` after each store. The app's role has create, write and delete on its own lines, and read only on everything else.
- **Never an alias that is one of the database's own words:** the release customers run passes an alias to the database unquoted, so the run's totals are `line_count`, `tap_count` and `day_count`, never `lines`.
- **What it sends outside:** nothing to anyone else. The service reads the site as the app's user (each sale's date, till, mode, return mark and lost-sale items; each POS day's date, till and lost-sale items; the asked items and the stores' stock) and writes only the app's runs and lines. It reads no customer and no amount.
