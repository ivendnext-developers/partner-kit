---
id: buying-price-follows-last-purchase
title: The buying price follows the last purchase
area: stock
topic: moves-and-orders
asks: The buying price we hold for an item follows what we last paid for it
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: agreed-supplier-price, price-change-approval
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): *Last Purchase Rate* went from 5.75 to 4.40 when an order at 4.40 was submitted; with the two ticks on, a draft order at 4.10 had already changed the buying price list
---
## What you build
Nothing to build. Each item keeps its *Last Purchase Rate*, brought up to date when a purchase order, receipt or invoice is submitted. To make the buying price list follow too, tick *Auto insert Item Price if missing* and *Update existing Price List Rate* in Stock Settings.

## Limits
- The list is updated when a line is entered, not when the document is submitted: a draft order can change the price.
- The same setting serves sales documents in Desk: a selling rate typed on one can write over the selling price list. Weigh that before you tick it.
- A new line does not take *Last Purchase Rate* by itself: an item with no list price comes in at 0 (run). On a purchase order, *Tools*, *Update Rate as per Last Purchase* fills it (read, not run).
- The list moves only when the person entering the line may change *Item Price* (Purchase Master Manager as shipped).
- Someone approving a cost change first is not this (the card *price-change-approval*).

## Tell the customer
iVendNext keeps what you last paid for each item; it can also copy the rates typed on purchase documents, drafts included, to your buying price list.
