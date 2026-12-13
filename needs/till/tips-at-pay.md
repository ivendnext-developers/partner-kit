---
id: tips-at-pay
title: A tip added at payment
area: till
topic: payment
asks: Customers add a tip when they pay, by card or in cash, kept apart from the sale
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
Tips switched on for a POS Profile with *Take Tips at Pay*, a *Tips Payable Account* and *Tip Presets (%)*; the cashier adds the tip at payment. Each part of a split payment may carry its own tip.

## Limits
- Off by default, for each POS Profile.
- The tip is kept off the sale: promotions, loyalty, the sales figures and commission never see it.
- No tip on a sale made offline, a sale with a third-party payer, a deposit, an instalment, an account payment or a sale sent to another till.
- A return refunds the bill, not the tip.
- Card tips show beside the day's expected figures at the close, not inside them.

## Tell the customer
Customers add a tip at payment; it is booked apart from the sale, ready to pay out to staff.
