---
id: several-brands-one-kitchen
title: Several brands sold from one kitchen
area: setup
topic: companies-and-servers
asks: One kitchen cooks for several brands, and each brand's till sells only its own menu
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the help site's *What iVendNext offers a restaurant* and the till's code in the December release; not run on a site
---
## What you build
Settings in iVendNext Desk: a store, till profile and price list for each brand; on each profile, the item groups of its menu. That brand's till sells only those groups and refuses another brand's dish at the add. Our Restaurant back office app takes every brand's ingredients from the one kitchen store.

## Limits
- A profile with no item groups listed sells every group; a till that takes payment for several brands lists none.
- An item missing from a brand's price list rings at 0 on that till.
- Not run on a site.

## Tell the customer
Each brand has its own till, menu and prices, and one kitchen cooks and stocks for them all.
