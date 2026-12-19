---
id: competitor-price-checks
title: Competitor prices checked in the aisle, and a price index
area: prices
topic: price-lists
asks: Staff capture competitors' prices by scanning in the aisle, and we see a price index against our prices
status: ready-with-limits
door: partner-page
blocked-by: -
recipe: recipes/competitor_prices.md
sample: samples/s80_competitor_prices
request: -
related: store-checklists
verified: run 2026-12-19 · on our version 16 bench (S80)
---
## What you build
A page of yours opened under **Apps** on iVendNext Handheld (release 27.1.0) and in Desk: staff pick the competitor, scan or search the item, see your store's own price (the till's `item_prices`) and type theirs, kept as one record per item checked; an hourly pass of your service keeps a weekly index by store and competitor, and for the whole chain. The sample does all of it.

## Limits
- The page needs a connection to open, and a person who signs in to iVendNext Handheld or iVendNext Desk; checks made without a signal wait on the device.
- A phone's camera is not read: the handheld's scanner, a code typed or a name searched.
- No Handheld screen changes: the page is yours, framed under **Apps** (the card *extend-handheld*).
- Prices on competitors' websites are a partner's data service, written as checks.

## Tell the customer
Staff record competitor prices on the handheld in the aisle, beside your own price, and a weekly price index by store and for the whole chain is kept for you.
