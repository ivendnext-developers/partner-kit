---
id: customer-orders-waiting-for-stock
title: Tell the store when an item a customer ordered at the till is in stock
area: stock
topic: alerts-and-reorder
asks: A store that took an order at the till for an item it did not have is told when the goods come in, with the customer to call, and keeps one list of the customers still waiting and those not yet told
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/orders_waiting.md
sample: samples/s73_orders_waiting
request: -
verified: 2026-12-23 · laptop (64 tests, 39 of 39 canaries RED) · our test bench, v16 (18 kinds of till sale, each counted by hand: every free unit right; a set paid for and to be collected, and a Desk order's unit after another order is collected, call nobody too early; two steps that a retailer added before and after Closed; the update keeps them; a clean uninstall)
---
## What you build
One record per undelivered line of an order taken at the till, your manifest's own, kept by a service every 15 minutes: *Waiting* while the store lacks the units, *In stock* when they come in (iVendNext e-mails the store's named person), *Customer told* (the staff's own workflow step), *Stock was there* when the store had them when the order was first seen, *Closed* when the order line is delivered, cancelled or its order closed. Stock is what the store's tills may still sell, less what is paid for and not collected yet and what other orders (web or Desk) hold there. The retailer can add steps of its own to the workflow.

## Limits
- The units are not held for the customer: a line *In stock* goes back to *Waiting* if they are sold before the call.
- Orders taken in Desk or on a web store are not followed; the units they hold are not offered to till orders.
- A set (a product bundle) is not followed.

## Tell the customer
The store hears the day the goods arrive which customer to call, oldest order first, with the customer's phone, and keeps one list of the customers still waiting until they collect; nothing changes at the till.
