---
id: range-by-store-cluster
title: Each store's range by its cluster or format
area: stock
topic: who-sees-stock
asks: Each store sells the range of its cluster and format
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: plan-each-stores-range
verified: run on a sandbox 2026-12-27 · release 26.12.0 (POS 3.0.0.791) through the till's own calls: an item outside the till's item groups was refused at payment (*Not sold at this till*). Read in the code: *Retail Item Availability* and the offline rule. The rest read on 2026-12-13
---
## What you build
Each till's profile lists the item groups it sells, in iVendNext Desk; give each cluster or format its profile.

## Limits
- Enforced at the till, online and offline; offline, a line already in the basket is not judged again.
- The profile's list is by item group. To take one item out of one store, mark it *Sold Out* there with no end time (*Retail Item Availability*, a record for each item and store, or for every store). That is not a range plan: for a range item by item, see *Plan each store's range item by item*. A new item's first distribution is a record of your own.

## Tell the customer
Each store format sells its own range, by item group.
