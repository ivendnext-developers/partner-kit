---
id: items-with-no-price
title: Items with no price are found before a cashier meets them
area: prices
topic: price-lists
asks: A list of items that have no price at the till, on any store's price list, with an alert when there are new ones
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/missing_prices.md
sample: samples/s87_missing_prices
request: -
related: derived-price-list
verified: 2026-12-24 · laptop (62 tests, 56 of 56 canaries RED) · our test bench, v16 (17 ways an item can be priced or not, asked of the till on both releases' code; a night, the hour after each way of putting it right, a night that stops early, 40 stores in one run, a full list, 30,000 items with 1.2 million stock records)
---
## What you build
A *Missing price* list in iVendNext Desk, your manifest's own: one line for each price list and item that the till would ring at 0, with why, how many stores hold it and a link that opens a new price filled in. Your service asks the till each night, looks again at the listed items every hour, and one e-mail says when there are new ones.

## Limits
- It does not stop the sale: the till rings the item at 0 until somebody adds the price.
- It checks the unit a tap rings, not every unit a barcode names.
- At most 500 lines on a price list at a time.

## Tell the customer
Every morning you see which items have no price at your tills, on which price list, at how many stores, and why, and a line goes by itself once the price is there.
