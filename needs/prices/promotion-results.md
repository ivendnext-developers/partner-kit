---
id: promotion-results
title: The results of any promotion, funded or not
area: prices
topic: promotions
asks: See what a promotion did once it ran, in total and by store (units, sales, discount given, margin, against the days before and the same days last year), and how many sales and customers used it, for a customer group's or birthday offer too, also when no supplier pays
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/supplier_funding.md
sample: samples/s70_supplier_funding
request: -
verified: 2026-12-26 · laptop (244 tests, 234 of 234 canaries RED) and a bench site (28 checks, every figure worked out by hand)
---
## What you build
The same funding record and Desk button as a supplier-funded promotion, with *Nothing (our own promotion)* as how the supplier pays. The service works out the promotion's results and clashes from the till's own record of what the promotion gave on each sale, and makes no claim: the promotion's cost is the discount it gave. It lays each store's units beside the days before and the same weekdays last year, and the site counts the sales and the customers that used the promotion.

## Limits
- One record a promotion: the team makes it beside the promotions it wants to judge.
- The promotion needs its start and end dates.
- The results are the promotion's items at its stores in its dates, sold with or without the promotion; the discount is what the till recorded the promotion gave.
- Customers are a number, never a list, and only those chosen on the sale at the till: a sale with none counts as a sale and not as a customer.
- A store opened since last year has nothing to compare: the result says how many there are.
- On a promotion suppliers fund in part, a funding of your own with no items gives the whole promotion's units, sales and lift; its net cost and margin leave out what the suppliers pay, so read them beside their fundings.

## Tell the customer
After any promotion, one press shows what it sold in every store, what it gave away, the margin, how it did against the days before and the same days last year, how many customers used it, and which other promotions ran on the same items at the same time.
