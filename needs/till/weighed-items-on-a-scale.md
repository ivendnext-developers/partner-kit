---
id: weighed-items-on-a-scale
title: Loose goods weighed on a scale, or sold from a scale label
area: till
topic: till-screen
asks: Weigh loose produce on the counter's scale and charge by weight, scan the label from a pre-pack scale, or print the deli counter's own weighed label
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: counter-drawer-printer-display, price-read-from-the-barcode
verified: read 2026-12-13 · the help site's *What iVendNext offers a grocery chain* and *a hardware chain*, and the till's code in the December release; not run on a site
---
## What you build
Items ticked *Is Weighted Item* in iVendNext Desk. At the till the weight becomes the line's quantity, which iVendNext prices: read from the counter's scale, or from the barcode on a pre-weighed scale label (a Barcode Mask: the card *price-read-from-the-barcode*).

At the deli counter, the clerk opens *Print label* on a weighed item, chooses *Scale label* and types the pack's weight; the label carries the weight and the pack's total in its barcode, and the cashier's scan rings it at that total.

## Limits
- A counter scale is read through the counter's hardware on that device; a phone reads none. Not run with a real scale.
- Typing a weight by hand, at the sale or on a deli label, needs the *Manual Weight Entry* right, and a typed sale weight is marked.
- A zero weight is refused; a weighed item cannot be sold without a weight.
- The label's barcode format is set for the store; each scale model is tried on site.
- A deli label needs the item's Barcode Mask to hold a weight, and the *Print Labels* right (on by default). The till prints it only when its own scan of the label reads back the same weight and total; a price changed later is not on labels already printed. Not run.
- The label goes to the device's print dialog, a counter till's label printer or the network label printer the till names. Not run.
- A label that carries a price scans only with a connection; offline the till says so. A label that carries only a weight scans offline.

## Tell the customer
Loose goods are weighed on your counter scale or scanned from a scale label and charged by weight, and the deli counter prints its own label that rings at the pack's total; each scale model is tried on site, and a hand-typed weight needs a right.
