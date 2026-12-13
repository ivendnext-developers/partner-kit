---
id: item-lookup-on-handheld
title: An item's price and stock looked up on a handheld, and its label queued to print
area: stock
topic: handheld-and-scanning
asks: Scan an item on the floor to see its price and stock, and queue a shelf label
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/12_handheld_and_other_apps.md
sample: none
request: -
app: ivendnext_handheld = iVendNext Handheld
related: shelf-labels-from-till
verified: read 2026-12-13 · Handheld's code in the December release; not run on a site
---
## What you build
iVendNext Handheld, our app: scan or search an item to see it and its stock; the label button adds it to the back office's label print list.

## Limits
- Stock is shown for the stores the user is set up for, not every store.
- *May Look Up Stock* is on by default; queuing a label needs *May Post Stock Documents*.
- Handheld does not print: a label waits in iVendNext Desk's print list, where someone picks the layout and prints it.
- Look-up needs a connection.

## Tell the customer
Staff scan an item on the floor to see its stock and queue its shelf label for the back office to print.
