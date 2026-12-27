# Sales vs last year

Keep last year's sales when a retailer changes system, and set this year's beside them. Sample: [S93](../samples/s93_sales_vs_last_year/README.md).

A past sale cannot come into iVendNext as a sale: it would need an open POS day, and it would book last year's stock and money again. What a buyer needs from last year is smaller: how much each store sold of each item in each month. Load that once, as rows that post nothing, and add it to what iVendNext sold.

**Who needs a licence** for *Sales vs last year*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Give the old rows a record type of their own, with a key made of its fields: `format:{store}-{item_code}-{month}`. A file loaded twice then counts once, and nobody has to check.
2. Read what each month holds first: each day's sales by till and by the invoices' store, and the old rows by month and store. These are small answers.
3. Decide which months can be compared, and leave every other month out of **both** sides.
4. Add up the sales' lines by item over those months, and the old rows by item. Ask iVendNext for the sums (`sum(...)` with `group_by`), never for the sales.
5. Match an item by its code, without spaces at the ends and whatever the case.
6. Write the figures, the lines and one sentence that says what was compared, in one save.

## The file

| Column | What goes in it |
|---|---|
| **Store code** | the store as Desk names it: its code, a dash and the company's short code (`S01 - ABC`) |
| **Item code** | the item's code in iVendNext, as text; the old system's code for an item that is not there |
| **Month** | `2026-07`, as text |
| **Quantity sold** | in the item's stock unit, returns taken off |
| **Net sales** | after discounts and before tax, returns taken off, in the company's currency |

- **One row a store, item and month.** A second row for the same three is refused, not added. So an export with a row a sale or a day must be added up first, or its other rows are missing.
- **An item code is text, not a link.** Last year holds items that are no longer sold. As a link, Data Import stops until each unknown code is matched to another item or its rows are skipped, and last year comes out too low.
- **A month is text with a save rule** (`pattern`). A spreadsheet turns `2026-07` into 1 July or *Jul-26*. Without the rule those rows load and are never counted. With it, Data Import refuses them in your own words: *Write the month as 2026-07.* In a spreadsheet, `=TEXT(C2,"yyyy-mm")` puts one right.
- **Stores by their bare code** (`S01`) load too: Data Import lists each store it does not know, and a person matches it once a file. That person needs a role that reads Warehouse beside *System Manager*, such as *Stock User*: without one Desk says *Insufficient Permission for Warehouse*.
- **A figure was wrong:** load the rows again as *Insert or Update Records*, with an *ID* column made of the three (`=A2&"-"&B2&"-"&C2`, with the store written as Desk names it). **A store, a code or a month was wrong:** delete those rows first. The key is made of those three, so a corrected row is a new row and the wrong one would go on counting beside it.
- **Files of up to 100,000 rows.** One took 6 minutes on our test bench, saved row by row in a background job. A job that is cut off goes on with **Retry** after the last row it loaded. Each file must end as *Success*: one loaded in part reads as lower sales. Other background work may wait behind it, so load outside store hours.

## The comparison

> sales = the till's sales + the invoices + the old system's rows, each before tax, after discounts, returns taken off

**Count a till order once.** The till books an order, each change of it and its hand-over as a POS Invoice of its own, and the hand-over makes a Sales Invoice too. Leave out the POS Invoices whose *transaction mode* is *Order*, *Delivery* or *Quotation*, and the Sales Invoices that a till's day close made (`is_consolidated`). Leave out opening invoices too (`is_opening`): a customer's balance brought from the old system is a Sales Invoice, and the old rows already hold its sales. The rest are the [daily flash's](daily_flash.md) rules. We compared the two on 29 kinds of sale and order, month by month: equal to the cent.

**Do not filter on a total of 0.** The flash leaves out a till sale whose total is 0, to pass over a payment on account. By item, that would lose both lines of a swap at the same price, and the quantity of a gift. A payment on account has no lines: with the lines joined it comes back as one row with no item and no amounts, which adds nothing.

**Compare only what can be compared.** A month counts when it is over, and when sales are held for it **and** for the same month a year before, at the stores asked for. Take *over* from the 2nd of the next month by UTC, and it holds in every time zone. April read on 10 April against a whole April is a false fall. Twelve months asked for in the third month on a new system, against the three the old file still covers, is a false boom. Name every month left out and why.

**Include the month of the change in the file,** up to the old system's last sale. Without it, that month holds iVendNext's part alone, and a year later it reads as growth. The app can only say so: *A part of a month is held for Quay Road from 12 April 2026.*

**Say what was compared, in the record.** The sentence names the months, the stores, where last year came from, each store that sold in one year only and each that holds a part of a month, the old codes that are not items in iVendNext with their amount, and the months left out. It stays true when somebody changes the store and has not pressed again.

**The lines add up to the figures above them.** Show the 999 largest changes either way, and add up the rest in one line.

![The lines of one comparison on our test bench](../samples/s93_sales_vs_last_year/screenshots/02_lines.png)

## Who sees which store

*Store* is required, and is a real link to Warehouse. So a user permission on a store keeps a person to that store's comparisons and that store's old rows, with no code of yours: to open, list, save and export. A blank store that meant *every store* would have opened the whole company to everyone. Untick *Apply To All Document Types* and make one for each of the two record types: a user permission for every document type also limits the manager at the till, where they hand over another store's orders. A store manager without one sees every store: say so.

The staff profiles iVendNext ships give the roles to name: *Buyer* (`Purchase User`), *Store Manager* (`Retail Manager`), *Accounts* (`Accounts User`) and *Stock Controller* (`Stock Manager`).

## When a press is not enough

A Desk button waits 10 seconds. Among 300,000 sales over two years, one month for 30 stores took 2 to 4 seconds on our test bench, and twelve months 20 to 35. So:

- **Size each read by the sales in it.** The day totals say how many sales each day holds: cut the days into runs of at most 50,000 (`svl.spans`). Read the days that hold none too: a day that sold only a gift or an even swap has a total of 0. No read is then long, however big the chain is, and a small retailer's whole year is one read.
- **Read four at a time.** A till selling beside a twelve-month comparison took 0.52 seconds a sale instead of 0.39, on a laptop doing both.
- **A press that runs out of time** marks the comparison *Working* and empties its figures, because the old lines answer another question. A pass every five minutes finishes it. It starts from the beginning each time, so give each retailer the time one comparison may take, never a share of what is left: with a share, a large one is started again for ever.
- **Send `modified` with the save.** If somebody changed the comparison while it was worked out, iVendNext refuses the save (`TimestampMismatchError`) and nothing is written over.
- **Cut an `in` list by its length as the address carries it,** not by a count: a site refuses a request line over 4,094 bytes (`chunks`). When every till of the company is asked for, name none.

## Limits

- At most 12 months in one comparison, and 1,000 lines.
- **The size of what the app keeps, on release 26.12.0.** iVendNext writes all an app's records to one private file before each update and uninstall, and a site on that release refuses a file over its *Max File Size (MB)*, which is 25 unless somebody set it. An old row takes about 530 bytes of that file and a line of a comparison about 1,400. So 48,000 old rows, or 19 comparisons of 1,000 lines, stop the next update. Have the administrator set it to 500 before the first load, and add 600 for every million rows, and let the people who compare delete what they no longer need. A million old rows make a file of 500 MB, written in half a minute on our test bench. **From release 27.1.0** an update writes no file, and an uninstall writes one of any size, so there is nothing to set.
- No receipt, customer or cashier: an old receipt is looked up in the old system.
- An item renamed later keeps its old code in the loaded rows.
- The same calendar month, not the same weekday: the daily flash has that.

## Make it your own

The prefix is a setting (`SVL_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually changes the calendar, or adds the cost of sales for the people who may see it.
