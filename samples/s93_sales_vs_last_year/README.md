# S93: Sales vs last year (`pp_svl`)

A retailer that changes system loses last year: no past sale can come into iVendNext as a sale. This app keeps **last year's sales by store, item and month**, loaded once, and sets this year's beside them. It is a summary, never an archive: no receipt, customer or cashier is in it.

| Where | What happens |
|---|---|
| **Old system sales** | one row a store, item and month: the quantity and the sales before tax. A System Manager loads the file with Data Import. A second row for the same three is refused, so a file loaded twice counts once |
| **Sales against last year** | a buyer or a store manager picks a store or a group of stores and presses **Compare**: each item's quantity and sales beside the same month a year before, the largest fall first |
| **Sales vs last year lines** | the lines of every comparison, to filter, sort and export. Filter it to one comparison before you add it up |

![A comparison on our test bench: a group of three stores, November 2026 against November 2025, the sales of both, and the sentence that says what was compared](screenshots/01_comparison.png)

![Its lines: each item's quantity and sales beside a year ago, the largest fall first, and an old code that is no item here](screenshots/02_lines.png)

Each month is the old system's sales plus iVendNext's own. So the month of the change is whole, and from the second year both sides are iVendNext's own with nobody changing anything.

**Industries:** every industry

**When to use it:** a retailer goes live on iVendNext and wants to read this year against last from the first full month, without keeping the old system open.

## Start from it

```bash
ivn new acme_last_year --from s93
```

## What to change

What a partner usually changes:

- **What counts as a sale:** `sold` and `invoiced` in `service/app.py`, and `svl.NOT_SOLD`. They are S68's rules (*Daily flash report*), so the two apps agree: change both or neither. One differs: S68 0.3.0 still counts opening invoices, and this app leaves them out.
- **Which months can be compared:** `svl.months_of`. A retail calendar (4-4-5 weeks) is a version of your own.
- **More columns from the old system,** such as the cost of sales: a field on *Old System Sales* and a sum in `by_item`. Everyone who reads the record sees it, so choose who may.
- **How much one press or one pass takes on:** `READ_BUDGET_S`, `SALES_A_READ` and `RETAILER_S`.
- **The names:** the record types in `manifest.json`; `SVL_PREFIX` names them for the service.

More: the [recipe](../../recipes/sales_vs_last_year.md).

**Who needs a licence:** a Desk user for each person who uses it. No till or Handheld licence is needed.

**The customer sets, in this order:**

1. On release 26.12.0, set **Max File Size (MB)** in System Settings to 500, and add 600 for every million rows you load. From release 27.1.0, leave this step out. On 26.12.0 iVendNext writes, before every update, all the app's records to one file, and past this limit (25 MB unless it is set) the update stops: at about 48,000 old rows, or 19 comparisons of 1,000 lines.
2. After the old system's last sale, make a CSV or Excel file with the columns *Store code*, *Item code*, *Month* (`2026-07`), *Quantity sold* and *Net sales*, added up to one row a store, item and month: a second row is refused, not added. Where an item has a new code in iVendNext, use the new one. Include the month you changed over, up to the old system's last sale, and keep the items that are no longer sold.
3. As a System Manager who also has *Stock User*, or another role that reads the stores, load it into *Old system sales* with Data Import, outside store hours: 100,000 rows took 6 minutes on our test bench.
4. Check each month's total by store against the old system's own report, before that system is switched off.
5. The role profiles *Buyer*, *Store Manager*, *Accounts* and *Stock Controller* can compare. Give a store manager two user permissions on their store, one for each of the app's two record types, or they see every store. A user permission for all document types would limit them at the till too, where they hand over another store's orders.

What the app's role may do, and no more:

- on the record types the app adds, read the old system's rows, and read and write the comparisons (`permissions` in `manifest.json`);
- from `role_rights`, read POS Invoice, Sales Invoice, POS Profile, Warehouse, Company, Item and Item Group.

It asks iVendNext for sums, grouped by item, day, till or store. It reads no sale's number, customer, cashier or payment, posts nothing, and keeps nothing between presses.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s93_sales_vs_last_year/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s93_sales_vs_last_year/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Add two rows to *Old system sales* for last month a year ago: an item you have, and a code you do not. Make a comparison for that store and press **Compare**: the first stands beside this year's sales, and the second reads *No item here*.
- Set *First month* eleven months back and press again: the months with nothing a year before are left out of both sides, and *What was compared* names them.
- Ask for this month: the answer says from which day it can be compared.

## What it does not do

- It holds no old receipt: none can be found, reprinted or returned from it, and it does not replace the records a retailer must keep by law.
- It compares the same calendar month. *Daily flash report* compares the same weekday, 52 weeks back.
- An item renamed later keeps its old code in *Old system sales* and reads *No item here*, until those rows are deleted and loaded again under the new code.
- It shows at most 1,000 lines: the 999 largest changes, and the others added up in one.
- One comparison takes at most 12 months. One that is too large for a press reads *Working*, and a pass every five minutes finishes it.

## Make it your own

The app's prefix is a setting (`SVL_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. To move a retailer's rows from the library's app to yours, export *Old system sales* and load the file into your record type, or use `tools/deploy/copy_records.py`.

## Versions

### 0.1.0

- First version in the kit: last year's sales loaded once, and a comparison by item, item group, store or month.
