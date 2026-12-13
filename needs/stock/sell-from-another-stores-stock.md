---
id: sell-from-another-stores-stock
title: Sell an item this store has run out of from another store's stock
area: stock
topic: moves-and-orders
asks: When an item is out of stock here, the cashier sees which store has it and sells it from there
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: branch-sees-own-stock
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
The till's *Other stores* view, switched on with Retail Setting *Use Inter Store transactions*: the cashier sees each store's stock of the item and sells it as an order on the store that has it, which picks and delivers it.

## Limits
- Off by default.
- Nothing is collected at the till: the customer pays when the other store delivers.
- Needs a named customer and a connection; items taken now and items from another store cannot share one sale.
- Only stores marked as retail stores are offered: those on the till's store list, or with no list the first 50 by name, so a chain of more than 50 lists each till's stores (the card *branch-sees-own-stock*).

## Tell the customer
When your store has run out, the cashier sells the item from another store's stock as an order that store delivers and is paid for on delivery.
