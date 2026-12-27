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
verified: read 2026-12-27 · the return code in release 26.12.0 (POS 3.0.0.791); on a sandbox of that release *Refund for promotional Items* was found off with nobody having chosen it. The rest: the help site's *Returning With a Receipt*, read on 2026-12-13; no return was run
---
## What you build
Settings in iVendNext Desk, on each item: untick *Returnable* for a final-sale item, and set its return days. The till then shows each line of a sale as returnable or not, with the reason, and refuses the line at the return: *not returnable*, or the date the window ended.

## Limits
- A manager can tick *Returnable* on the item to let one through; there is no override on the till.
- A profile's *Store for returned goods* books returned stock to a returns store rather than the shelf.
- An item sold on a promotion comes back only when Retail Setting's *Refund for promotional Items* is ticked. Check it on every site: it can be off without anyone having chosen that. Off, the till refuses the line: *promotion item. This store doesn't refund it*.
- No return was run on a site.

## Tell the customer
Final-sale items are refused at the till's return; other items come back within the days you set, and items sold on a promotion only where you switch that on.
