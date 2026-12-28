# S54: Sell-through by size (`pp_sst`)

This app shows which sizes and colors of each style sell, store by store. A fashion retailer's buyer wants to know which sizes and colors sell out and which stay on the shelf. The buyer names an item group or one style, the stores and a start date, and presses **Work out sell-through**. For each style, color, size and store, the app writes the units sold at the till since that date, the units still in stock, and the sell-through. The sizes appear in the order their attribute gives them. Both figures come from the retailer's reports, never from a copy.

![What the install will change, read before you consent](screenshots/01_install.png)

**Industries:** Fashion and footwear

**When to use it:** the retailer sells styles in sizes and colors (clothing, footwear, sportswear) and wants sell-through per size in each store, from their till sales and stock.

## Start from it

```bash
ivn new acme_sellthrough --from s54
```

## What to change

What a partner usually changes:

- the figures: stock turn or weeks of cover beside the sell-through, or a size curve the buyer planned, in `sst.py` (`rows_of`, `sell_through`);
- the sales: the online store's or wholesale orders as well as the till's (read *Item-wise Sales Register* too, and add its `report` entry and the reads it needs to `role_rights`), in `service/app.py`;
- what follows: a transfer request for a size sold out in one store and in stock in another, or a markdown list for sizes that do not sell;
- the service's address: `allowed_urls` and the endpoint in `manifest.json` name the sample's test address; write your service's address there;
- the record types' prefix: the `SST_PREFIX` setting of the service (default `PP SST`).

More: the [recipe](../../recipes/shop_reports.md).

**The install gives the role its rights.** The manifest's `role_rights` give the role **PP SST Integration**:

- the two reports, *POS Sale Report* and *Stock Projected Quantity* (a `report` entry each);
- Read and Report on POS Invoice;
- Read on Item, Item Attribute, Warehouse and UOM;
- Select only on POS Profile, Item Group, Customer and Customer Group.

So the app's user reads every store's figures in the two reports, and the retailer's administrator grants none of them manually. This needs POS build `2.1.0.697` or later, the first that takes a Report in `role_rights`.

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:** the buyers (Stock Managers and Sales Managers) and their *Select* on Item Attribute and Warehouse: a role of the retailer's is the retailer's to grant, so the manifest cannot.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Sell a few sizes of one style.
- In Desk, make a run for that style and press Work out sell-through; the sales show by size.
- Close the till day when you are done.

## Versions

### 1.0.6

- **The button goes on when iVendNext moves a report to the background.** It does so after one run of over 15 seconds, anyone's. The button then wrote nothing and asked for a tick that Desk cannot save. It now asks for the rows at once (`ignore_prepared_report`, [the recipe](../../recipes/shop_reports.md#1-run-a-report)).
- A report that does not answer in time is said in words, with what makes the run shorter. The manifest is unchanged: in a copy of S54, take `service/app.py` and `sst.py`.

### 1.0.5

Manifest 0.1.6: the app's side menu in Desk is headed *Sell-through by size*, not by its prefix, and the description names no code.

- **A changed order counts once.** The till books a change as a new order beside the old one, and *POS Sale Report* adds up both, so an order of 2 changed to 3 read as 5 sold. An order now counts as it was last changed, on the day it was first placed: one placed before *Sold since* and changed after it is not in the run.
- A canceled order placed before *Sold since* no longer takes its units off the other sales. The app reads the changed and canceled orders with the Read the role already has (`order_lines_off` in `sst.py`).

### 1.0.4

- Desk shows plain names (Sell-through run, Sell-through by size) through the manifest's `translations` block, so a search for *sell-through* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.1.4.

### 1.0.3

- The install gives the app's role its two reports and every read and lookup they ask for (`role_rights`, with a `report` entry for each report), so the retailer grants none manually. A refused report's message no longer asks the retailer to check the rights the setup names. Needs POS build `2.1.0.697`.

### 1.0.2

- An order and the delivery made against it count as one sale: the delivery's units come off, and the order stays the sale. The app reads deliveries made against orders (POS Invoice and its lines) with the Read the role already has.

### 1.0.1

- The press asks no confirmation, and a *Sold since* after today runs and shows nothing.

### 1.0.0

- First version in the kit: sell-through by size and color, store by store, from two of the retailer's reports.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
