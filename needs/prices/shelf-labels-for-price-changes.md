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
verified: 2026-12-23 · laptop (71 tests, 65 of 65 canaries RED) · our test bench (five stores: one with a walk-in customer on a price list of its own, one whose walk-in customer has its own price, one with no till, one on a list in another currency; each label equal to its own till's price, on the till of 26.12.0 and of 27.1.0; a wrong price typed over, deleted, moved to a later day or given to one customer brought the right label back once; an unchanged pass made nothing; a clean uninstall)
---
## What you build
A service that runs every hour and makes, for each store whose prices changed, one list on iVendNext's own label list (*Item Label Printing*): the items the store stocks whose price changed since its last list, or whose dated price started or ended, or whose wrong price was taken back, each at the price that store's own till charges today, with its barcode. The store prints the list with the list's own *Print Labels*, as it prints labels from receiving. A mark, *Price changes*, labels the app's lists, and the list shows each one's store.

## Limits
- Promotions are worked out at the till and are not on the labels.
- A wrong price taken back (deleted, moved to a later day, given to one customer) puts the right label on the next list, for labels listed in the last seven days.
- A store needs a label format: its own *Shelf label format*, the Handheld's *Default Label Format*, or the site's only one.
- Electronic shelf labels are a partner's connector.

## Tell the customer
Every morning each store finds the lists of shelf labels whose price changed, at the price its tills charge, and prints each with one press.
