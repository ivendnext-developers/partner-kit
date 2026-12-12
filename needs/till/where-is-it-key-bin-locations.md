---
id: where-is-it-key-bin-locations
title: A Where is it? key that names the bin an item sits in
area: till
topic: till-screen
asks: The cashier presses a key and the till says which aisle and bin an item sits in
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/manifest.md
sample: samples/s2_bins
request: -
verified: carried 2026-12-12 from sample S2's README · the key has not been pressed on a till by us
---
## What you build
Your manifest adds the stock areas, aisles and bins, and what is in each bin, as records the retailer's stock manager keeps in a Desk workspace; a small service answers the till's *Where is it?* key with the bin. Start from sample S2.

## Limits
- It records only where an item sits: stock and valuation stay in iVendNext.
- A location, aisle or bin name is one name across all the retailer's stores, so a chain begins each store's names with its own prefix.
- Not pressed on a till by us.

## Tell the customer
Staff keep the bins in Desk, and the cashier presses *Where is it?* on an item to be told its bin; stock and values are not changed.
