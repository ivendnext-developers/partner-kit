---
id: price-file-for-counter-scales
title: The store's prices sent to its counter scales
area: prices
topic: price-lists
asks: Send each store's items to its counter scales (PLU download), so nobody types into a scale
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/shelf_labels.md
sample: samples/s72_shelf_labels
request: -
related: weighed-items-on-a-scale, electronic-shelf-labels
verified: 2026-12-24 · laptop (214 tests) · our test bench (packs labelled from the file rung at the till: each line equal to its label and to the same weight keyed by hand; a till of 26.12.0 beside one of 27.1.0); not run with a real scale or label system, nor the collecting script on Windows
---
## What you build
A service keeps a CSV file for each store that asks for one: the scale's number for the item (PLU), the item code, barcode, name, unit, price and shelf life. Each price is the answer of that store's own till in that hour, because the till charges the price inside a scale's barcode. A short script on the computer beside the scales collects the file with a key and puts it in the folder the scale software loads.

## Limits
- It needs iVendNext release 27.1.0 or later: an earlier till does not tell an app which price it charges a walk-in customer. Until then the record says so and the scales keep the prices typed into them.
- An item goes on the scale by the kilogram, the pound or the piece. It is ticked *Is Weighted Item* or linked to a *Barcode Mask*. What cannot go is left out and named.
- A store whose tills sell from two price lists or in two currencies gets no file.
- A pack already labelled is charged at its label. Give a new counter price a start date of tomorrow or later.
- The file is CSV: a scale maker's own format, a second language or ingredients are a partner's version. Not run with a real scale.

## Tell the customer
From iVendNext release 27.1.0, a price file for your counter scales is ready within the hour of a change, at the price your tills charge. Your scale software loads it, and nobody types a price twice.
