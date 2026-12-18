---
id: companions-from-what-customers-buy-together
title: Companion items suggested from what customers buy together
area: prices
topic: fees-and-add-ons
asks: Work out which items customers buy together, suggest them to the merchandisers, and have the till offer the ones they accept when the item is scanned
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/bought_together.md
sample: samples/s77_bought_together
request: -
related: offer-add-on-at-scan
verified: 2026-12-16 · laptop (50 tests) · our test bench, v16 (till sales of a barbecue with charcoal, a cover and the bench's most common item: the count equal to the database's own, each sale once; charcoal suggested, the common item, a weighed item and one in too few baskets never; accepted by the merchandiser and offered by the till after the item's typed companion) · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
A hosted function that counts, once a night, the till's sales holding a *main item* (an item of a group the retailer ticks) into weekly tallies on the retailer's site, each sale once, and suggests up to three companions per main item: bought with it in at least five baskets, in at least 5% of its baskets, and twice as often as in all baskets. A merchandiser accepts or rejects each one (a workflow); an accepted one is added to the item's companion rows, at the item's own price and never added by itself, so the till offers it as if typed by hand.

## Limits
- An accepted companion is offered at every store: companion rows have no store.
- The till offers companions on every scan of a main item, so only considered buys should be ticked, never staples.
- Only POS Invoices are counted: the till's sales.

## Tell the customer
When an item is scanned the till offers what your customers most often buy with it, chosen by your merchandisers from your own sales.
