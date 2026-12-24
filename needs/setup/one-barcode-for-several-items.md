---
id: one-barcode-for-several-items
title: One barcode shared by several items
area: setup
topic: items-and-units
asks: The same barcode is on several items, such as a wine's vintages, and the till asks which one
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: style-in-sizes-and-colours, batches-and-expiry, first-expiry-first-out
verified: read 2026-12-24 · the item, scan and variant code in release 26.12.0 (POS 3.0.0.791) and the help site's *Scanning and searching* and *Selling Tracked Items*; not run on a site
---
## What you build
A setting in iVendNext Desk, one of two:
- **Each has its own price or stock:** make one template item with the attribute that tells them apart (*Vintage*), and a variant for each. Take the shared barcode off the old item, and put it on the template. A scan opens the chooser, and the cashier picks the vintage.
- **All sell at one price:** make one item with *Has Batch No*, and a batch for each vintage. A scan adds the item, and the till asks for the batch at Checkout.

## Limits
- iVendNext refuses the same barcode on two items, so the items must become one template or one item first.
- An item that has been sold or received cannot start using batches, and an existing item is not turned into a variant: make new items, and move the stock to them.
- The cashier has one more tap at each scan of a shared barcode.
- With batches, the till takes the batch by itself when only one has stock for the line.
- The chooser offline: not run.

## Tell the customer
One scan, then the cashier picks the vintage from a short list; each keeps its own stock.
