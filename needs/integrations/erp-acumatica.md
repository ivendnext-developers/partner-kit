---
id: erp-acumatica
title: An ERP on Acumatica
area: integrations
topic: erp
asks: Our Acumatica ERP receives sales, stock moves and purchasing
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_acumatica = Acumatica
verified: carried 2026-10-15 · not re-run
---
## What you build
Our Acumatica connector. Ask us which release carries it for the customer.

## Limits
- About 2.75 complete sales a minute per connection (about 165 an hour): size the busiest hour against it.
- One ERP per company.
- Our Sage X3 connector is not built yet.

## Tell the customer
Our connector books the stores' sales into Acumatica; we size it against your busiest hour first.
