---
id: sell-by-each-box-or-case
title: Selling by the piece, the box or the case
area: setup
topic: items-and-units
asks: Sell an item by the piece, the box or the case, with the right stock taken off
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the help site's *Editing the Basket* and *Unit of Measure* and the till's code in the December release; not run on a site
---
## What you build
A setting in iVendNext Desk: the item's units and how many of one make another, with a barcode for each unit. The cashier changes a line's selling unit, or scans the box's own barcode, and the till sells that unit and takes the right number of pieces off stock. A unit that allows part quantities sells by length or weight, such as rope by the foot.

## Limits
- Each unit must be on the item's list of units before it can be sold.
- The till refuses a part quantity in a unit that does not allow one.
- A box's barcode scanned in a Handheld count adds the pieces in the box.
- Offline: not run.
- Not run on a site.

## Tell the customer
Items sell by the piece, the box or the case, and stock is kept right in pieces.
