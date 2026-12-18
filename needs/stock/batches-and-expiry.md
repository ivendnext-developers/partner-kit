---
id: batches-and-expiry
title: Batches and expiry dates
area: stock
topic: batches-and-expiry
asks: Track batches and their expiry dates
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's lot capture and lot policy in the December release, and the help site's *Selling Tracked Items*; not run on a site · read 2026-12-18: release 26.12.0's notes (the lines marked 26.12.0, not run)
---
## What you build
A setting in iVendNext Desk: tick *Has Batch No* and *Has Expiry Date* on the item. Goods are received into their lots with an expiry date, and at the till each line of the item takes its lot, which prints on the receipt. Which lot the till offers is the card *first-expiry-first-out*.

## Limits
- A lot item scanned on a sale needs its lot before it can be charged.
- A recalled, quarantined or expired lot is refused at the scan, on the till and on iVendNext Handheld; a lot short in the store is named with the lot and the store (release 26.12.0). Recalling a lot is our Expiry and recall app (the card *recall-and-disposal*).
- Not run on a site.

## Tell the customer
Each batch and its expiry date is tracked from receipt to sale.
