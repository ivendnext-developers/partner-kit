---
id: agreed-supplier-price
title: A supplier's agreed price, with its least quantity and dates
area: stock
topic: moves-and-orders
asks: The price we agreed with a supplier, with its minimum quantity and its dates, on every order
status: ready-with-limits
answer: standard
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: buying-price-follows-last-purchase, distributor-ordering-and-invoices
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): with a rule of 1.55 from 24 up, an order for 23 took the list's 2.00, one for 24 took 1.55, and one dated after *Valid Up To* took 2.00
---
## What you build
Nothing to build: a buying *Pricing Rule* in iVendNext Desk with the supplier, the item, *Min Qty*, *Valid From*, *Valid Up To* and the rate. An order line for that supplier, of at least that quantity and inside the dates, takes the price.

## Limits
- A price with a supplier and dates but no least quantity is an *Item Price* row on the buying price list.
- Pricing Rules are for buying only. Prices at the till are price lists and promotions.
- Nothing picks the cheapest supplier by itself.

## Tell the customer
Each agreed supplier price is kept with its least quantity and its dates, and comes onto the order by itself.
