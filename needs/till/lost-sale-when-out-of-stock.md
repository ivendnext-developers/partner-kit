---
id: lost-sale-when-out-of-stock
title: A sale lost to an empty shelf, recorded at the till
area: till
topic: till-screen
asks: When an item is out of stock, the cashier records the lost sale, or sees another store's stock
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: sell-from-another-stores-stock
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
The till's out-of-stock sheet, where the store does not sell below zero: other stores' stock, an alternative item, the sale recorded as lost, or carry on.

## Limits
- *Not today* records the item only, with no quantity or reason, on the sale, or on the day when no sale is open.
- No report of lost sales ships: an outside app or a report of your own reads them (the card *run-a-shop-report*).
- Other stores' stock follows the card *sell-from-another-stores-stock*.

## Tell the customer
When the shelf is empty, the cashier records the lost sale or finds the item in another store; the records are yours to report on.
