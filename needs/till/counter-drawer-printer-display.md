---
id: counter-drawer-printer-display
title: The cash drawer, receipt printer and pole display at the counter
area: till
topic: till-screen
asks: The drawer opens on a cash sale, the receipt prints with no print window, and the pole display shows the sale
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
app: hw_integration = Counter hardware
verified: read 2026-12-13 · the App library's Counter hardware card; not run on a site
---
## What you build
Our Counter hardware app, an App library app sold by key: a hardware profile for each counter in the back office, chosen on the counter's POS Terminal, with QZ Tray on the counter's computer.

## Limits
- For the counter only: a phone or a handheld has no drawer that opens by itself.
- The drawer opens only for a payment method set to open it (usually Cash).
- QZ Tray's certificate may need a licence from QZ.
- Try the customer's own drawer, printer and pole display before go-live.

## Tell the customer
At each counter the drawer opens on a cash sale, the receipt prints straight away and the pole display shows the sale; we try your own devices first.
