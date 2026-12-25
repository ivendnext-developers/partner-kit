---
id: collection-queue-at-the-till
title: The store's pickup and curbside board on the till
area: till
topic: till-screen
asks: The store sees its pickup and curbside orders, from the tills and the web store alike, moves each from picking to ready to handed over, and the customer hears when it is ready
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: click-and-collect-board, delivery-or-collection-order-at-the-till, online-shop-woocommerce
verified: read 2026-12-13 · the help site's *Click and Collect* and the till's pickup board code in the December release; not run on a site
---
## What you build
Nothing to build: the till's *Pickup & delivery* board (*Pickup & curbside* on release 26.12.0), for anyone whose Retail Permission sells or takes orders. It lists the store's orders to collect: till sales marked Pickup, Curbside or Ship to Home, orders from another store collected here, and web or Desk orders with a customer's order number delivered from this store's warehouse. Each moves one way, Picking, Ready, Handed over, and every till in the store sees the change at once. A web order's *Ready* posts its delivery note (scan the unit of a serial item) and the web store tells the customer; what a pay-at-collection web order still owes is taken on the board with *Take* once it is billed.

## Limits
- *Notify* on a till sale tells the store's tills and e-mails the customer when an e-mail is on file; a walk-in hears nothing. No text message.
- An order shows for seven days from when it was placed, then leaves the board and stays in Desk. Handed-over orders show for the day.
- Empty offline, on purpose.
- An order from another store is handed over only after its delivery is done in *Order & delivery*.
- A web order split across two stores shows on neither; one delivered in full from Desk shows Ready until it is handed over.
- Not run on a site.

## Tell the customer
Each store works its pickup, curbside and web collect orders on the till's board, from picking to ready to handed over, with every till in the store kept up to date and the customer e-mailed when the order is ready, where an address is on file.
