---
id: return-to-supplier-on-handheld
title: Goods returned to the supplier, scanned on a handheld
area: stock
topic: handheld-and-scanning
asks: Return goods to the supplier against what we received, by scanning on a handheld
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/12_handheld_and_other_apps.md
sample: none
request: -
app: ivendnext_handheld = iVendNext Handheld
related: receiving-and-counts-on-handheld, supplier-returns-followed-to-the-credit
verified: read 2026-12-13 · Handheld's code in the December release; not run on a site
---
## What you build
iVendNext Handheld, our app: the user picks the store's goods receipt and scans the lines going back to the supplier.

## Limits
- Only against an existing goods receipt.
- Each user needs *May Return Goods to a Supplier* (off by default).
- A return to the supplier is a receipt marked as a return: an outside app that adds stock on every receipt must check the mark.
- Posting needs a connection. Lines scanned without one stay on the device, and the user reviews and posts them from *Held work* when it is back; nothing posts on its own.

## Tell the customer
Stores return goods to the supplier by scanning them on a handheld against the delivery they came on.
