---
id: pick-pack-deliver-on-handheld
title: Orders picked, packed and delivered on a handheld
area: stock
topic: handheld-and-scanning
asks: Pick an order's items, pack them and deliver them by scanning on a handheld
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/12_handheld_and_other_apps.md
sample: none
request: -
app: ivendnext_handheld = iVendNext Handheld
related: pick-task-from-a-sales-order
verified: read 2026-12-13 · Handheld's code in the December release; not run on a site
---
## What you build
iVendNext Handheld, our app: the picker opens a pick made in iVendNext Desk, scans each item (and each unit's serial where it has one), packs and delivers it.

## Limits
- Picks are made in iVendNext Desk (the card *pick-task-from-a-sales-order*); Handheld works through them.
- Packing records nothing on its own; delivering posts one delivery per customer.
- Each user needs *May Post Stock Documents* (off by default).
- Posting needs a connection. Lines scanned without one stay on the device, and the user reviews and posts them from *Held work* when it is back; nothing posts on its own.

## Tell the customer
Store staff pick, pack and deliver orders by scanning on a handheld.
