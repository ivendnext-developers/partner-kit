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
related: sell-from-another-stores-stock, lost-sales-by-store-and-week
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
The till's out-of-stock sheet, where the store does not sell below zero: other stores' stock, an alternative item, the sale recorded as lost, or carry on.

## Limits
- *Not today* records the item only, with no quantity or reason, on the sale, or on the day when no sale is open.
- The till does not add the lost sales up: the card *lost-sales-by-store-and-week* does, by store and week beside the stock.
- Other stores' stock follows the card *sell-from-another-stores-stock*.
- The sheet offers an alternative item only from the item's Item Alternative rows, and Desk refuses those rows until *Allow Alternative Item* is ticked on the item. At a pharmacy with *Pharmacy counter rules*, offer a generic this way only for medicines sold without a prescription: on a prescription sale, Pay refuses an item the prescription does not name.

## Tell the customer
When the shelf is empty, the cashier records the lost sale or finds the item in another store; the records are yours to report on.
