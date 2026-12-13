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
verified: carried 2026-10-15 · not re-run; what it does read 2026-12-13 from the App library's Acumatica card
---
## What you build
Our Acumatica connector, an App library app sold by key. It brings items (size and colour matrices too), units, prices, vendors, customers and warehouses from Acumatica, sends the stores' sales, returns and tenders to it, and brings back the stock movements and purchase orders released there. You add it to the site with its key.

## Limits
- Ask us which release carries it for the customer before you quote it: each connector is proved against the customer's own system before it goes live.
- About 2.75 complete sales a minute per connection (about 165 an hour): size the busiest hour against it.
- One ERP per company.
- Acumatica works out its own tax on the sales sent to it.
- Customers made at the till are sent to Acumatica, and their phone, e-mail and address then stay in step both ways.

## Tell the customer
Our connector books the stores' sales into Acumatica; we size it against your busiest hour first.
