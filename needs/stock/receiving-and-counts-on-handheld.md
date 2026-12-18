---
id: receiving-and-counts-on-handheld
title: Receiving and stock counts on Handheld
area: stock
topic: handheld-and-scanning
asks: Receive goods and count stock with a handheld scanner
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/12_handheld_and_other_apps.md
sample: none
request: -
app: ivendnext_handheld = iVendNext Handheld
verified: read 2026-12-13 · the App library's iVendNext Handheld card, the help site's *Receive stock*, *Count stock* and *Your documents*, and Handheld's code in the December release; not run on a site · read 2026-12-18: release 26.12.0's notes (the lines marked 26.12.0, not run)
---
## What you build
iVendNext Handheld, our app, set up for the stores: goods received against a purchase order (serials, batches and the supplier's delivery note), and stock counted item by item, blind if the store chooses, with the difference posted as a stock reconciliation. Each user needs a Retail Permission (*Handheld Operator*, or *Handheld Manager*), the stock roles and their stores.

## Limits
- Posting needs a connection. Lines scanned without one stay on the device, even through sign-out, and the user reviews and posts them from *Docs*, *Held work*, when it is back; nothing posts on its own.
- A held count can post for 7 days unless the store sets another number; after that it is counted again.
- Receiving more than ordered follows the site's settings, and an expired batch is refused when the receipt is saved.
- *Goods Receipt PO* and *Review receipt* take the supplier's delivery-note number; a scanned lot shows its expiry, a lot's quantity can be typed, and *Review receipt* lists each line's lots before saving; a wrong goods receipt can be cancelled (release 26.12.0).
- A count posts at once: Handheld has no approval step, and a posted count is not cancelled; a new count replaces it.
- Handheld's one extension point is an app page under **Apps** (release 27.1.0): your own page, framed, never a change to a Handheld screen.

## Tell the customer
Stores receive and count on Handheld; work scanned without a connection is kept on the device for the user to post when it is back, and a held count may have to be counted again.
