---
id: layaway-and-special-orders
title: Layaway, a deposit now and the goods at the last payment
area: till
topic: payment
asks: Customers put goods on layaway with a deposit, pay in instalments and take them home when paid
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
Layaway at the till, set up in iVendNext Desk on the Layaway tab of Retail Setting: the minimum deposit, the number of instalments, the cancellation fee and the days after the last due date before a plan is forfeit. The cashier takes the deposit, then each instalment, and the last payment hands the goods over.

## Limits
- On by default: Retail Setting *Layaway Enabled*, the POS Profile's *POS Layaway*, and the cashier's *May Take Layaway* right; switch any off to refuse it.
- Needs a named customer and a connection: a plan cannot start offline. The minimum deposit is 20% when none is set.
- Each deposit or instalment is one payment, by card, or in cash at a till with a drawer.
- A deposit is the customer's advance, not a sale: no revenue and no stock move until the goods go out.
- A plan cannot hold an order from another store, a gift card or a quote being converted.

## Tell the customer
Customers pay a deposit and instalments at the till and take the goods at the last payment; the deposit is held as their advance until then.
