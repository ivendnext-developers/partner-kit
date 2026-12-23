---
id: expiry-markdown
title: A markdown on stock as its expiry date nears
area: prices
topic: price-lists
asks: Mark down perishable stock automatically as its expiry date nears, by our own steps, so it sells before we throw it away
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/expiry_markdown.md
sample: samples/s38_expiry_markdown
request: -
verified: 2026-10-22 · bench · read 2026-12-22: release 26.12.0's code and the App library's Expiry markdown card (1.0.11), for the offline and price-list limits
---
## What you build
Markdown steps on each perishable item group (25% off from 5 days before expiry, 50% off from 2 days), and a **Mark down** button on the Batch list. A manager ticks the lots expiring this week and presses it: your service writes each lot's own price on the retailer's selling price list, valid until the lot's expiry date, and changes it when the lot reaches its last step. The till already rings a lot at its own price and prints its lot label.

## Limits
- A manager presses it, once a day: there is no run without a press.
- Lot-tracked items only: an item with no lots has no expiry date.
- While a lot has a price of its own on a till's selling list, that till does not sell lot-tracked items offline; each press removes up to 20 of the app's expired ones (a lot price you typed yourself stays until you delete it).
- Before a line is priced, the item's tile or a scan can show another lot's price; the line and the receipt carry the right one.
- A price by the pack (*Packing Unit*) does not apply to a marked-down lot, so six can cost more than six fresh ones where the step is smaller than the pack's discount.
- A customer with a price of their own, for the item or for the lot, pays it on a scanned lot, not the markdown.
- An item's own barcode rings the lot the retailer picks (Stock Settings); a scanned lot label rings that lot.
- One set of steps per item group. The lot's price goes on your selling list, and the same percent comes off your other selling lists in that currency that price the item; rounded down to the currency's smallest unit; put steps only on groups whose every item may be sold below its price (price-regulated medicines too).
- After the first press, restart the tills before they go offline.
- A price the retailer typed for a lot is never changed.
- A lot already marked down keeps its price when the item's price changes: press Mark down again.
- Up to 100 lots a press, and as many as the service writes in 5 seconds; press again for the rest.

## Tell the customer
Each morning your manager presses one button, and the lots near their expiry date sell at your own markdown until they expire; the cashier does nothing new.
