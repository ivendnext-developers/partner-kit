---
id: own-order-or-warehouse-system
title: The customer's own order or warehouse system
area: integrations
topic: online-shops-and-orders
asks: Our order-management or warehouse system linked to the stores
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/connected_app.md
sample: none
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
Your outside app over the API and the event feed; the customer's systems stay its own, and you connect to them.

## Limits
- The feed reports a change after it is saved, so your app corrects after the fact.

## Tell the customer
The order and warehouse systems exchange records with iVendNext through our app.
