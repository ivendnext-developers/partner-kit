---
id: reprint-receipt
title: A receipt reprinted
area: documents
topic: receipts
asks: Reprint a receipt for a past sale
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
Reprint is part of the till: give the cashier's role the reprint permission, or a manager approves each reprint.

## Limits
- The reprint is marked Duplicate and prints the same receipt number.
- Offline, only an offline sale's provisional slip can be printed again.
- A reprint prints the sale's own booked tax lines, so the old VAT rate stays (read, not run).

## Tell the customer
The cashier can reprint the receipt of a past sale.
