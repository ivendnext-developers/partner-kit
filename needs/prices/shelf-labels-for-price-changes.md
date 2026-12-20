---
id: shelf-labels-for-price-changes
title: Each store's shelf labels to reprint when prices change
area: prices
topic: price-lists
asks: When a price changes, by hand, by an app or when a dated price starts or ends, each store gets the list of shelf labels to reprint at the new price, ready to print
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/shelf_labels.md
sample: samples/s72_shelf_labels
request: -
related: electronic-shelf-labels, shelf-labels-from-till
verified: 2026-12-15 · laptop (45 tests, 39 of 39 canaries RED) · our test bench (two stores on one price list: one list a store at the price its till charges, a box at its box price, only stocked items, no customer's price; an unchanged pass made nothing; a changed price made a list holding only it; a dated price listed on its morning; the label printer saw only their store's lists and read their print data; a clean uninstall)
---
## What you build
A service that runs every hour and makes, for each store whose prices changed, one list on iVendNext's own label list (*Item Label Printing*): the items the store stocks whose price changed since its last list, or whose dated price started or ended, each at the price that store's till charges today, with its barcode. The store prints the list with the list's own *Print Labels*, as it prints labels from receiving. A mark, *Price changes*, labels the app's lists, and the list shows each one's store.

## Limits
- Promotions are worked out at the till and are not on the labels.
- A price row deleted by hand leaves nothing to read: that label is printed from the till.
- A store needs a label format: its own *Shelf label format*, the Handheld's *Default Label Format*, or the site's only one.
- Electronic shelf labels are a partner's connector.

## Tell the customer
Every morning each store finds the lists of shelf labels whose price changed, at the price its tills charge, and prints each with one press.
