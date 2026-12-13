---
id: outside-fiscal-result
title: An outside fiscal service's result on the sale
area: integrations
topic: payments-and-fiscal
asks: The tax authority's result, QR code and seal on each sale and receipt
status: ready-with-limits
door: fiscal-reader
blocked-by: -
recipe: contracts/pages/fiscal_reader.md
sample: none
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
A fiscal reader: the outside fiscal service writes its result on the sale, and the receipt prints only when it is back.

## Limits
- When the fiscal service is down, the sale waits and its receipt is held until a result arrives; the till does not retry for you.
- The store's country must have *Clearance required* turned on first.
- A sale made offline gets its result only after the till reconnects; the customer leaves with the provisional slip.

## Tell the customer
Each receipt carries the tax authority's result, from your fiscal service.
