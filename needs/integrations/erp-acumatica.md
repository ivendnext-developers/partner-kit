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
verified: read 2026-12-13 · the App library's Acumatica card and the help site's *What syncs today*, *Limits to expect* and *Go-live checklist*; not run on a site
---
## What you build
Our Acumatica connector, an App library app sold by key. Acumatica stays the books and the master data: items (size and colour matrices too), units, prices, vendors, customers and warehouses come from it, and stock movements and purchase orders released there reach the stores. The stores' sales, returns and tenders, till closings, transfers, counts, store purchase orders and receipts go to it within minutes. You add it to the site with its key.

## Limits
- Ask us which release carries it for the customer before you quote it: each connector is proved against the customer's own system before it goes live.
- One iVendNext site connects to one Acumatica company, and the links between records cannot be changed afterwards; Acumatica's endpoint must be 24.200.001 or later.
- A sale reaches Acumatica within about two minutes: commit to no number of sales a minute, or of tills, per connection.
- Prices arrive overnight unless you choose every 15 minutes or more, so a promotion can stay charged up to a day past its end.
- Stock levels and exchange rates never cross: only movements, and each warehouse's one opening count.
- Where shelf prices include tax, Acumatica's net price is charged as gross: settle tax and rounding with the customer before go-live (the go-live checklist).
- An item made only in iVendNext never crosses, and its sales wait; a customer made at the till needs a customer group before it crosses.
- Each session of an OAuth connection takes an Acumatica licence seat: count them.

## Tell the customer
Our connector keeps Acumatica as your books and master data and sends the stores' sales, returns and tenders to it within minutes; tax, prices and timing are agreed with you before go-live.
