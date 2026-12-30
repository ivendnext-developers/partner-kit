# Compare items at the till

Show two or three items side by side on the till, with their price, stock and details, from a page that writes nothing. Sample: [S86](../samples/s86_compare_items/README.md).

The till shows one item at a time, and iVendNext has no place for an item's specification. This app adds one text box to the item and one key to the till.

**Who needs a licence** for *Compare items*: a Desk user for whoever types or imports the details, sets up alternatives or changes the till theme. Salespeople need none beyond the till's. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

![Compare on a counter till, on a demo site: two phones and an alternative](../samples/s86_compare_items/screenshots/01_compare_on_the_till.png)

## Steps

1. Add one `Small Text` field to the **Item** (`custom_fields`), and read it as lines: a name, a colon, a value.
2. Declare a [partner page](partner_page.md) as a **Till key** that is sent no user and no sale and answers nothing. It then opens with nothing rung up.
3. Check the signed context on your server at every call, before any read.
4. Find the item: the site's barcode lookup first, then the item code, then every word typed, in any order.
5. Read each item by named fields, its template for what a variant does not have, the till's own price (`item_prices`) and the units on hand (below).
6. Show the first item at once, then its alternatives.

## One box, not two record types

A record of row names for each item group and a record of values for each item give a fixed order, and two more screens to keep in step. One text box is typed where the item manager already works, pastes from a supplier's sheet as it is, and imports as one column:

![Details to compare on an item, one detail a line](../samples/s86_compare_items/screenshots/02_details_on_the_item.png)

A supplier's sheet with a column for each detail becomes the one column with a formula: `="Screen size: "&B2&CHAR(10)&"Battery: "&C2`.

Put a field you want people to fill in a section of its own that opens with the form. After *Description* it would have been inside a folded section, and nobody would have seen it.

## The units on hand, as the till counts them

⛔ **Do not show `actual_qty` from Bin alone.** Where a chain books its sales at the end of the day, Bin still counts everything sold since the morning. On our test bench, five on the shelf and two sold today read 5 in Bin, and 3 on the till.

Read the engine's report *Stock Projected Quantity* (`run_report` with [`ignore_prepared_report`](shop_reports.md#1-run-a-report)), one item and one store a call, and take `actual_qty` less `reserved_qty_for_pos`, less the Bin row's `reserved_stock`. The report adds a total row: count only the row that names your item and your store. It needs *Read* on Item and the report itself in `role_rights`, and no right on a sale.

## A page and the cursor

A browser lets a page inside a frame take the cursor only once someone touches it. So a scan made the moment the page opens goes nowhere. Ask for a tap in the page's first line, take a tap anywhere on it, and put the cursor back in the box after every answer. After **Close** a scan sells again. On a tablet, put the cursor there with `inputMode` *none*, and set it to *search* when the box itself is tapped, or the keyboard covers the page after every scan.

Two scans can follow each other faster than your server answers. Let the later one own the page's words, and still show the item of the earlier one.

## The key on the till

From release 27.1.0 the install puts a page's key on the tills, and the retailer has nothing to do. On release 26.12.0, and for an app that was installed there, it does not: the retailer opens the till theme in **POS Studio**, switches **Compare** on under **Apps** and saves. A theme that came with the till cannot be changed: **Save as a new theme**, then **Apply to…**. On a tablet the key may be under **More**.

## Limits

- Release 26.12.0 refuses a manifest with a Handheld page whole. Ship the till key first, and add the Handheld page in a version for sites on 27.1.0.
- The sale is not sent, so the page cannot start from the last item rung up. Sending it is a new consent, and it carries the cashier and the customer.
- A price list of the customer's own, an offer and any added tax are the till's to work out. Say so under the price.
- Where a store reserves stock for orders, the till on 26.12.0 takes those units off twice, so it may hold back more than the page shows, until 27.1.0.
- An item's private picture opens for nobody outside the site: show a placeholder.

## Make it your own

The prefix is a setting (`CMP_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually adds fixed rows for each item group, or a product data service as the source of the details.
