---
id: putaway-rules-for-received-stock
title: Received stock put away by rules, into bins that hold their own stock
area: stock
topic: moves-and-orders
asks: When goods come in, the system says where each item goes, by priority and by how much each location holds
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/04_configure_first.md
sample: none
request: -
related: where-is-it-key-bin-locations, receiving-and-counts-on-handheld
verified: run on a sandbox 2026-12-13 · POS 2.1.0.749 · two rules on two bins (child warehouses); a Desk receipt with Apply Putaway Rule split one item across the bins and was then refused by a setting; a receipt over a bin's capacity refused, one within it saved; not run: a submitted receipt, a stock entry, the Handheld
---
## What you build
Bins as child warehouses under the warehouse, each holding its own stock, and a Putaway Rule in iVendNext Desk for each item and bin, with a priority and a capacity. A purchase receipt, or a material receipt or transfer, written in Desk with *Apply Putaway Rule* ticked fills the bins in priority order up to their free space.

## Limits
- Splitting one item across bins needs Buying Settings' *Allow Item to be added multiple times in a transaction*. With it off (as on the sandbox), the split receipt was refused: "Same item cannot be entered multiple times."
- The Handheld's **Goods Receipt PO** never applies the rules: stock goes to the warehouse the receiver picks (read from the Handheld's code).
- A bin's capacity is checked on every receipt into it, the Handheld's included: on the sandbox 25 into a bin of 10 was refused, 8 saved. A disabled rule still refuses (read from the code).
- The Bin locations app only notes where an item sits and does not follow stock (the card *where-is-it-key-bin-locations*); bins that follow stock are these child warehouses.

## Tell the customer
Your bins are locations in iVendNext that hold their own stock, and receipts written in iVendNext Desk fill them by your putaway rules, in priority order and up to each bin's capacity.
