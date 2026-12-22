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
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791), its notes and the till's changelog; not run on a site
---
## What you build
A setting in iVendNext Desk: a price list as the *Default Price List* of the customer, or of its customer group. With the customer on the sale, the till charges the customer's list, then the group's, then the store's.

## Limits
- An item missing from the customer's list, or priced 0 on it, rings at the store's own price; with *Use prices from Default Price List as fallback* ticked in Selling Settings, the default list's price comes first. So a 0 on the customer's list does not make an item free.
- The customer must be on the sale before the lines are priced.
- Offline, from release 26.12.0, the till rings the customer's own price once the customer is on the sale, as it does online, and, with the fallback on, an item missing from the store's list rings at the default list's price offline too (read, not run).
- Not run on a site.

## Tell the customer
Trade and member customers are charged their own price list at every till, with the store's prices for everyone else.
