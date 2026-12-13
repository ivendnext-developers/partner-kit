---
id: call-numbers-for-counter-orders
title: A call number on each counter order
area: documents
topic: receipts
asks: Each counter order gets a short number we call out when it is ready
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the help site's *Switch on your restaurant* and the till's code in the December release; not run on a site
---
## What you build
A setting in iVendNext Desk: tick *Call Numbers* on the POS Profile and give each till a *Call Number Prefix*. Each paid sale gets its till's next number for the day, such as *A-17*, on the receipt and the kitchen ticket.

## Limits
- Numbers start again each day.
- Each till's prefix must differ in a store; left empty, a store with several tills uses the till's name.
- Offline: not run.
- Not run on a site.

## Tell the customer
Each counter order carries a short number on the receipt and the ticket, to call out when it is ready.
