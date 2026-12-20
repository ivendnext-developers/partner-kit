---
id: promotion-results
title: The results of any promotion, funded or not
area: prices
topic: promotions
asks: See what a promotion did once it ran (units, how many were on the promotion, sales, discount given, margin, lift against the days before, other promotions on the same items), also for the retailer's own promotions that no supplier pays for
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/supplier_funding.md
sample: samples/s70_supplier_funding
request: -
verified: 2026-12-20 · laptop (96 tests, 79 of 79 canaries RED)
---
## What you build
The same funding record and Desk button as a supplier-funded promotion, with *Nothing (our own promotion)* as how the supplier pays. The service works out the promotion's results and clashes from the till's own record of what the promotion gave on each sale, and makes no claim: the promotion's cost is the discount it gave.

## Limits
- One record a promotion: the team makes it beside the promotions it wants to judge.
- The promotion needs its start and end dates.
- The results are the promotion's items at its stores in its dates, sold with or without the promotion; the discount is what the till recorded the promotion gave.
- On a promotion suppliers fund in part, a funding of your own with no items gives the whole promotion's units, sales and lift; its net cost and margin leave out what the suppliers pay, so read them beside their fundings.

## Tell the customer
After any promotion, one press shows what it sold, what it gave away, the margin and the lift against the days before, and which other promotions ran on the same items at the same time.
