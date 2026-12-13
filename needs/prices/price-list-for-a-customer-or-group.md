---
id: price-list-for-a-customer-or-group
title: A customer's own price list
area: prices
topic: price-lists
asks: A contractor, trade customer or club member is charged their own prices
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: member-price-by-tier, derived-price-list
verified: read 2026-12-13 · the help site's *Price Lists* and *What iVendNext offers a distributor* and the till's code in the December release; not run on a site
---
## What you build
A setting in iVendNext Desk: a price list as the *Default Price List* of the customer, or of its customer group. With the customer on the sale, the till charges the customer's list, then the group's, then the store's.

## Limits
- An item missing from the customer's list takes its price from Selling Settings' *Default Price List* only where *Use prices from Default Price List as fallback* is ticked; otherwise put every item they buy on their list.
- The customer must be on the sale before the lines are priced.
- Offline: not run.
- Not run on a site.

## Tell the customer
Trade and member customers are charged their own price list at every till, with the store's prices for everyone else.
