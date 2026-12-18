---
id: delivery-or-collection-order-at-the-till
title: A delivery or collection order taken at the till, with a deposit
area: stock
topic: moves-and-orders
asks: Take an order at the till for delivery or for collection on a later day, with a deposit and the rest paid at hand-over
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: sell-from-another-stores-stock, layaway-and-special-orders
verified: read 2026-12-18 · release 26.12.0's notes and the till's changelog at its tag; not run on a site
---
## What you build
Nothing to build: the till's order screen. The order goes on a delivery plan, with its dates and delivery charge, and the customer's address, or on the store's pickup plan for a day. The cashier takes a deposit (half, full or any amount) at the normal checkout, split across ways to pay if the customer likes, and the balance when the goods are delivered or collected on the chosen day.

## Limits
- Needs a named customer, a plan for every line and the customer's address (on 26.12.0 a collection needs it too; it can be typed at the till); checked again when the order is submitted.
- One visit can send an item home today and order the rest with a deposit: nothing is rung twice.
- The cashier needs the Retail Permission *Order* (off by default) or a manager's approval (read in the till's code).
- An order with a serial or lot item is handed over at a register, where the unit is scanned.
- Delivery charges come from the plan; the cashier does not type them.
- Not run on a site.

## Tell the customer
Customers order at the till for delivery or for collection, pay a deposit, and pay the rest when the goods are handed over.
