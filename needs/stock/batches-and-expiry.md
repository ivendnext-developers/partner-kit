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
verified: read 2026-12-13 · the till's lot capture and lot policy in the December release, and the help site's *Selling Tracked Items*; not run on a site
---
## What you build
A setting in iVendNext Desk: tick *Has Batch No* and *Has Expiry Date* on the item. Goods are received into their lots with an expiry date, and at the till each line of the item takes its lot, which prints on the receipt. Which lot the till offers is the card *first-expiry-first-out*.

## Limits
- A lot item scanned on a sale needs its lot before it can be charged.
- Recalling a lot is our Expiry and recall app (the card *recall-and-disposal*).
- Not run on a site.

## Tell the customer
Each batch and its expiry date is tracked from receipt to sale.
