---
id: offer-check-before-it-starts
title: An offer checked before its first day (margin, items below cost, stock)
area: prices
topic: promotions
asks: Before a promotion reaches the tills, see the margin it leaves beside the margin now, which items would sell below cost, how many units it takes to earn the same, and which stores are short of stock against what the same days sold last year
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/supplier_funding.md
sample: samples/s70_supplier_funding
request: -
verified: 2026-12-25 · laptop (215 tests, 202 of 202 canaries RED) and a bench site (28 checks, every figure worked out by hand)
---
## What you build
A record beside the promotion and one Desk button. Before the promotion's first day, the service prices one full deal of each item as the till does, takes off the tax and the store's own cost, and lays the offer beside the units that the same weekdays sold a year ago. It writes the two margins, the units needed, the items below cost by name, and each store's stock against those units. From the first day on, the same button works out the results.

## Limits
- It is a sum, not a forecast: it does not say how many more will sell.
- A multi-buy is read as if every customer took the full deal.
- Goods sold by weight have no margin here: the till takes an offer off whole units only.
- Stock is today's, and the store's own: what a depot holds, or what sells before the first day, is not in it.
- It reads the store's price list, never a price made for one customer.

## Tell the customer
Check next week's offers on Thursday: one press says what each one leaves after cost, which items would sell at a loss, and which stores need stock.
