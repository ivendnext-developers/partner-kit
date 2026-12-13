---
id: warranty-check-at-till
title: A warranty check at the till
area: till
topic: questions-during-the-sale
asks: Check a product's warranty at the till
status: ready-with-limits
door: till-key
blocked-by: -
recipe: recipes/point_handler.md
sample: samples/s1_warranty
request: -
verified: read 2026-12-13 · the App library's Warranty terms and Repairs by serial number cards; not run on a site
---
## What you build
Our Warranty terms app, from the App library (free), keeps each item's warranty term; it does not show them at the till by itself. Showing them is a till key: the key calls your service with the sale's lines, and your service answers with the warranty, as a message the cashier reads (the sample). A serial's *Warranty until* date is kept by our Repairs by serial number app.

## Limits
- Till keys answer online only: the key is dimmed on an offline till.
- When your service is down, a press tells the cashier it could not finish, nothing is added, and the sale goes on.
- The key's request carries no money and no serial numbers: read them from the booked sale, after it is booked.

## Tell the customer
Each item's warranty is kept in iVendNext, and a key a partner builds shows it to the cashier for the items in the sale, while the till is online.
