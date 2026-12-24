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
related: shelf-price-check, electronic-shelf-labels, shelf-labels-from-till
verified: 2026-12-24 · laptop (145 tests, 114 of 114 canaries RED) · our test bench (three label faults before and after, each label equal to its own till's price: a price by the pack, a pack at the unit's price, a walk-in customer's own price changed alone; an unchanged pass made nothing; a clean uninstall)
---
## What you build
A service that runs every hour and makes, for each store whose prices changed, one list on iVendNext's own label list (*Item Label Printing*): the items the store stocks whose price changed since its last list, or whose dated price started or ended, or whose wrong price was taken back, or a pack that rings the changed unit's price, each at the price that store's own till charges today, with its barcode. The store prints the list with the list's own *Print Labels*, as it prints labels from receiving. A mark, *Price changes*, labels the app's lists, and the list shows each one's store.

## Limits
- Promotions are worked out at the till and are not on the labels.
- A wrong price taken back (deleted, moved to a later day, given to one customer) puts the right label on the next list, for labels listed in the last seven days.
- A store needs a label format: its own *Shelf label format*, the Handheld's *Default Label Format*, or the site's only one.
- Electronic shelf labels take the same app's price file (the card *electronic-shelf-labels*).

## Tell the customer
Every morning each store finds the lists of shelf labels whose price changed, at the price its tills charge, and prints each with one press.
