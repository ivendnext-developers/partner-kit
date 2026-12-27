---
id: sell-from-another-stores-stock
title: Sell an item this store has run out of from another store's stock
area: stock
topic: moves-and-orders
asks: When an item is out of stock here, the cashier sees which store has it and sells it from there, shipped to the customer's home or collected at that store
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: branch-sees-own-stock
verified: read 2026-12-27 · the till's *Other stores* and delivery plan code in release 26.12.0 (POS 3.0.0.791), and the help site's *What iVendNext offers* pages read on 2026-12-13; not run on a site
---
## What you build
The till's *Other stores* view, switched on with Retail Setting *Use Inter Store transactions*: the cashier sees each store's stock of the item and sells it as an order on the store that has it. For each line the cashier picks *Ship to Home*, with the customer's delivery address, or *Collect at Store*, where the customer collects it at that store. The store that has it picks it, and delivers or hands it over, scanning the unit for a serial item.

## Limits
- Off by default.
- From *Other stores*, nothing is collected at the till: the customer pays when the other store delivers or hands it over. On a sale or order with a delivery plan the cashier can instead set the store each item goes from (*Delivery stores*, which lists store names, not their stock), and the customer pays in full now, or a deposit now and the rest later.
- Needs a named customer with an address, a *Fulfillment Plan for Order* on the selling store's warehouse, and a connection; from *Other stores*, items taken now and items from another store cannot share one sale.
- One order may hold lines from several stores, with one delivery address for the order.
- Only stores marked as retail stores are offered: those on the till's store list, or with no list the first 50 by name, so a chain of more than 50 lists each till's stores (the card *branch-sees-own-stock*).
- Not run on a site.

## Tell the customer
When your store has run out, the cashier sells the item from another store's stock as an order that store ships to the customer or keeps for collection, paid on delivery or at collection, or at the till when the sale is set up as a delivery order.
