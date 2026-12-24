---
id: electronic-shelf-labels
title: Electronic shelf labels changed when a price changes
area: prices
topic: price-lists
asks: Electronic shelf labels changed when a price changes or a dated price starts, from a price file (CSV) for each store
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/shelf_labels.md
sample: samples/s72_shelf_labels
request: -
related: price-change-approval, shelf-labels-for-price-changes, price-file-for-counter-scales
verified: 2026-12-24 · laptop (214 tests) · our test bench (packs labelled from the file rung at the till: each line equal to its label and to the same weight keyed by hand; a till of 26.12.0 beside one of 27.1.0); not run with a real scale or label system, nor the collecting script on Windows
---
## What you build
A service keeps a CSV file for each store that asks for one: every item the store stocks that has a price, at the price its till charges before promotions. It is brought up to date within the hour of a price change and made anew each morning. The label system loads it from a folder; a short script on the retailer's own computer collects it with a key.

A small chain whose label system takes one file a day can do with less: a saved report over the app's label lists, mailed each morning as a CSV. Raise its *No of Rows* (100 as it comes), sort it by *Price changes up to*, oldest first, or a price changed twice ends on the old one, and give each store a label format. (Read in the code, not run: send it once by hand first.) It is mailed just after midnight, so it can miss a price that starts that day.

## Limits
- Promotions are not in the file: the till works them out.
- A label system that must confirm each change, or takes its own format, needs a connector of its own: an outside app that reads the prices and sends them to the label maker (recipe *connected app*).
- A site with more than 50,000 items on sale gets no file.
- On release 26.12.0 a store whose walk-in customer has a price list of its own gets the POS Profile's prices, and the file names no currency.

## Tell the customer
Your electronic shelf label system gets a fresh price file for each store within the hour of a price change, and prices dated for a day are in it that morning.
