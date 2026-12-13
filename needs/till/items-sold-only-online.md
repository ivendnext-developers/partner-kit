---
id: items-sold-only-online
title: Some items sold only while the till is online
area: till
topic: limits-on-a-sale
asks: Prescription or controlled items cannot be sold while the till is offline, and the rest of the store keeps selling
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
In iVendNext Desk, tick *POS: Sell Only When Connected* on an item group, or name an item field in Retail Setting's *POS: Sell Only When Connected (Item Field)*; the till refuses those items offline, at the scan and at Pay.

## Limits
- A group covers every group under it; a field may mark at most 2,000 items.
- The till refreshes its list each time it starts up online: a change made during an outage reaches it at its next online start.
- If the till cannot read the whole list, it refuses every item while offline.
- A sale already paid offline is never refused when it syncs; its remarks name the item.

## Tell the customer
The items you name are sold only while the till is online; everything else keeps selling through an outage.
