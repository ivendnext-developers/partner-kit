---
id: item-blocked-from-sale
title: An item blocked from sale at every till at once
area: till
topic: limits-on-a-sale
asks: Block an item from sale at every till, or at some stores, at once
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: range-by-store-cluster
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
Disable the item, or untick its sales flag, in iVendNext Desk; every online till refuses it.

## Limits
- An offline till learns of the block at its next connection: not run.
- For some stores only, by item group on the till's profile (the card *range-by-store-cluster*).
- A recalled batch is blocked by the Expiry and recall app (the card *recall-and-disposal*).

## Tell the customer
Block an item once and every online till refuses it; an offline till at its next connection.
