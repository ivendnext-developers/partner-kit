---
id: purchase-order-on-handheld
title: A purchase order made by scanning the shelf on a handheld
area: stock
topic: handheld-and-scanning
asks: Make a purchase order for a supplier by scanning the shelf on a handheld
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/12_handheld_and_other_apps.md
sample: none
request: -
app: ivendnext_handheld = iVendNext Handheld
related: approval-by-amount
verified: read 2026-12-13 · Handheld's code in the December release; not run on a site
---
## What you build
iVendNext Handheld, our app: the user chooses the supplier, scans the items with their quantities, sees each line priced, and posts the purchase order.

## Limits
- Each line is priced from the supplier's price list; a user tied to one price list gets that list.
- Each user needs *May Post Stock Documents* (off by default).
- An approval of the order is a workflow in iVendNext Desk (the card *approval-by-amount*), not a step in Handheld: not run.
- Posting needs a connection. Lines scanned without one stay on the device, and the user reviews and posts them from *Held work* when it is back; nothing posts on its own.

## Tell the customer
Staff build a purchase order by scanning the shelf on a handheld, priced as they scan.
