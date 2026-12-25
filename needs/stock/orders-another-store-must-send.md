---
id: orders-another-store-must-send
title: The orders a store must send for sales taken at another store
area: stock
topic: moves-and-orders
asks: The store that has the stock sees the orders other stores took from it, and is told when a new one comes in
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: sell-from-another-stores-stock, collection-queue-at-the-till
verified: run on our test bench 2026-12-16 · POS 2.1.0.0 on v16 · a sale at one store of an item from another store's stock: the order was filed with the sending store, listed under Picking on that store's board and not on the selling store's
---
## What you build
Nothing to build: when a cashier sells from another store's stock (the card *sell-from-another-stores-stock*), the order is filed with the store that has the item, and it appears on that store's *Pickup & delivery* board (*Pickup & curbside* on release 26.12.0) on the till under **Picking** (the card *collection-queue-at-the-till*). The tills signed in to that store are told at once when one comes in (read in the till's code; the bench measured the board). Set up:
- Retail Settings: *Use Inter Store transactions* ticked.
- Each store: *Is Retail Store* ticked on its warehouse, and a till (POS Profile) of its own, which its staff use for the board.
- Each selling store's warehouse: a *Fulfillment Plan for Order* (how its orders are delivered). Without it the till refuses: *No delivery plan is set up for orders here.*
- The customer named, with an address of their own.

## Limits
- An order shows on the board for seven days from when it was placed, then stays in Desk only.
- The live update reaches only the tills signed in to that store's POS Profile; a store with no till open is told nothing and sees the order when it next opens the board.
- Offline the board is empty, on purpose.

## Tell the customer
The store that has the stock sees each order other stores took from it on its tills' pickup board, with no app to install.
