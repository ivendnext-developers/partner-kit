---
id: return-disposition
title: Returned goods sent to a returns store, not straight back on sale
area: till
topic: cash-voids-returns
asks: Each returned item sent back to stock, to a damaged or quarantine store, or back to the supplier
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: reason-codes, returns-store-checked-and-sent-on, returned-goods-checked-by-app
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
The till's profile names the store every return goes to: a returns or quarantine store someone checks, or none to put it back in stock.

## Limits
- On release 26.12.0 the cashier does not choose per item: every return from that till goes to the one store. From 27.1.0 the cashier marks each line *Back to shelf* or *Not for sale*, and only what is not for sale goes there, unless the till's profile starts every return as not for sale.
- To check each piece there and send it on, see *returns-store-checked-and-sent-on* (a few returns a week) and *returned-goods-checked-by-app* (returns every day).
- Returns made in iVendNext Desk are not routed.
- Back to the supplier is the card *return-to-supplier-on-handheld*; why it came back is the card *reason-codes*.

## Tell the customer
Returns taken at a till go to one returns store per till that someone checks, not straight back on sale. From release 27.1.0 the cashier can put a good piece back on the shelf at once.
