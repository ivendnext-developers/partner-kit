---
id: central-kitchen-production-and-waste
title: A central kitchen's production and waste
area: stock
topic: moves-and-orders
asks: Our central kitchen makes batches from its recipes, books what it wasted, and sends the batches to the outlets
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: production-station, recipes-off-stock, transfers-on-handheld
verified: read 2026-12-18 · the help site's *What iVendNext offers a restaurant*, release 26.12.0's notes, and the POS engine's menus and starter profiles in it; not run on a site
---
## What you build
Set-up in iVendNext Desk. Each batch item has a recipe (a Bill of Materials, on the Stock workspace). A Work Order takes the ingredients off the kitchen's stock and books the batch into it; waste is a stock entry of the *Write-off (damaged)* type (the card *write-off-damaged-stock*). A stock transfer sends the batches to the outlets. A fresh counter that records made, wasted and cut at a screen uses Production station instead (the card *production-station*).

## Limits
- From 26.12.0 manufacturing is not in a customer's menus: open Work Order from the search bar. Its records and rights are unchanged.
- The kitchen manager needs the Manufacturing User role: no starter profile carries it.
- A work order short of an ingredient is refused unless the site allows negative stock.
- Not run.

## Tell the customer
Your central kitchen books each batch from its recipe and each loss in iVendNext Desk, and sends the batches to your outlets.
