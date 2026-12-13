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
verified: carried 2026-10-15 · not re-run; the connection line read 2026-12-13 in Handheld's code in the December release
---
## What you build
Handheld, our app, set up for the stores.

## Limits
- Posting needs a connection. If it drops, the lines already scanned stay on the device, even through sign-out, and the user reviews and posts them from *Held work* when it is back; a held count can expire and is counted again.
- A count has no in-app approval step.
- Handheld offers no extension point.

## Tell the customer
Stores receive and count on Handheld; work scanned without a connection is kept on the device for the user to post when it is back, and a held count may have to be counted again.
