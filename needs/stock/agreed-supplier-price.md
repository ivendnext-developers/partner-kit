---
id: agreed-supplier-price
title: A supplier's agreed price, with its least quantity and dates
area: stock
topic: moves-and-orders
asks: The price we agreed with a supplier, with its minimum quantity and its dates, on every order
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: buying-price-follows-last-purchase, distributor-ordering-and-invoices
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
Nothing to build: a buying *Pricing Rule* in iVendNext Desk with the supplier, the item, *Min Qty*, *Valid From*, *Valid Up To* and the rate. An order line for that supplier, of at least that quantity and inside the dates, takes the price.

## Limits
- A price with a supplier and dates but no least quantity is an *Item Price* row on the buying price list.
- Pricing Rules are for buying only. Prices at the till are price lists and promotions.
- Nothing picks the cheapest supplier by itself.
- Read in the code of release 26.12.0, not run: try the rule one unit below the least quantity.

## Tell the customer
Each agreed supplier price is kept with its least quantity and its dates, and comes onto the order by itself.
