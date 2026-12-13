---
id: price-read-from-the-barcode
title: The price read from the item's barcode
area: prices
topic: price-lists
asks: One item code sells at many prices, because the price is printed in the label's barcode
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: weighed-items-on-a-scale
verified: read 2026-12-13 · the help site's *Barcode Masking* and *Scanning and searching* and the till's code in the December release; not run on a site
---
## What you build
A setting in iVendNext Desk: a Barcode Mask that says where the item, the price or the weight sit in the barcode. The till reads the label: a price becomes the line's price, a weight its quantity. A one-off piece with no label takes a typed price within the cashier's limits.

## Limits
- A label that carries a price needs a connection; offline the till says so.
- A whole return of the sale takes the same price back.
- Not run on a site.

## Tell the customer
Labels you print carry their price in the barcode, and the till rings each piece at its own price.
