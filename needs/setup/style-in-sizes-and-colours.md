---
id: style-in-sizes-and-colours
title: One style in sizes and colours
area: setup
topic: items-and-units
asks: One style in many sizes and colours, each with its own barcode and stock
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: sell-through-by-size-and-colour
verified: read 2026-12-13 · the help site's *Scanning and searching* and *Creating a Variant Item* and the till's code in the December release; not run on a site
---
## What you build
A setting in iVendNext Desk: a template item with its attributes (size, colour), and a variant item for each combination, with its own barcode and stock. At the till, adding the style opens a chooser for each attribute, and scanning a variant's barcode adds it at once.

## Limits
- The template itself is never sold: only its variants.
- Offline: not run.
- Not run on a site.

## Tell the customer
Each style is one product with its sizes and colours; the cashier picks the size and colour, or scans the tag.
