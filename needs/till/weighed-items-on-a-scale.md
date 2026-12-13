---
id: weighed-items-on-a-scale
title: Loose goods weighed on a scale, or sold from a scale label
area: till
topic: till-screen
asks: Weigh loose produce on the counter's scale and charge by weight, or scan the label from a pre-pack scale
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: counter-drawer-printer-display
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
Items ticked *Is Weighted Item* in iVendNext Desk. At the till the weight becomes the line's quantity, which iVendNext prices: read from the counter's scale, or from the barcode on a pre-weighed scale label.

## Limits
- A counter scale is read through the counter's hardware on that device; a phone reads none. Not run with a real scale.
- Typing a weight by hand needs the *Manual Weight Entry* right, and the line is marked as typed.
- A zero weight is refused; a weighed item cannot be sold without a weight.
- The label's barcode format is set for the store; each scale model is tried on site.

## Tell the customer
Loose goods are weighed on your counter scale or scanned from a scale label and charged by weight; each scale model is tried on site, and a hand-typed weight needs a right and is marked.
