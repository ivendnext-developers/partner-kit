---
id: returnable-days-and-final-sale
title: Items that cannot be returned, and a return window for each item
area: till
topic: cash-voids-returns
asks: Some items are final sale, and others can come back only within so many days
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: return-with-or-without-the-receipt
verified: read 2026-12-13 · the help site's *Returning With a Receipt* and the till's code in the December release; not run on a site
---
## What you build
Settings in iVendNext Desk, on each item: untick *Returnable* for a final-sale item, and set its return days. The till then shows each line of a sale as returnable or not, with the reason, and refuses the line at the return: *not returnable*, or the date the window ended.

## Limits
- A manager can tick *Returnable* on the item to let one through; there is no override on the till.
- A profile's *Store for returned goods* books returned stock to a returns store rather than the shelf.
- Not run on a site.

## Tell the customer
Final-sale items are refused at the till's return, and every other item can come back within the days you set for it.
