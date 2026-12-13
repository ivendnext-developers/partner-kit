---
id: till-on-phone-tablet-counter
title: A till on a phone, a tablet or the counter
area: till
topic: till-screen
asks: One till for our counters, phones and tablets: scan, take payment, give receipts, handle returns and close the day
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
app: ivendnext_mpos = iVendNext POS
related: counter-drawer-printer-display
verified: read 2026-12-13 · the App library's iVendNext POS card; not run on a site
---
## What you build
iVendNext POS, set up in iVendNext Desk: each seller a POS user with the stores they may sell in, and a POS Terminal for each counter or phone. On each device the till opens in the browser at the site's till address and is added to the home screen; each device has its own layout.

## Limits
- The site's address must be secure (HTTPS); the partner sets that up.
- Counter devices (drawer, printer, pole display), loyalty and payment providers are their own apps (for example the card *counter-drawer-printer-display*).
- Each other need card says what the till does offline.

## Tell the customer
One till runs on your counters, phones and tablets, in the browser, each with its own layout.
