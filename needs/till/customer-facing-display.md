---
id: customer-facing-display
title: A second screen that faces the customer
area: till
topic: till-screen
asks: The customer sees each item, the total and the change on their own screen, with our pictures while the till is idle
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: counter-drawer-printer-display
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791) and the help site's *POS Terminal*; not run on a site
---
## What you build
Settings in iVendNext Desk: tick *Has Customer Display* on the POS Terminal, and choose the pictures and the questions on the POS Profile (*Idle Screen Profile*, *Feedback Screen Profile*). While idle the screen shows the store's pictures, logo or name; during a sale the lines, each payment and the change; after it a code the customer scans for the receipt, and your questions, one at a time.

## Limits
- It runs in a browser window: a second monitor on the till's own device, or a PC or tablet of its own. That device signs in with a staff user made for the screen, with *Is Device User* ticked: signing in there as the cashier signs the till out.
- One screen per till; to change it, select *Release Customer Display* on the POS Terminal first.
- Offline it stops updating: it keeps the last picture until the till is back online.
- It shows pictures, not video.
- It is a display: the customer answers your questions on it but does not pay or sign there.
- Two-line pole displays are a different need: the card *counter-drawer-printer-display*.

## Tell the customer
A second screen shows your customers their items, what they pay and their change, plays your pictures between sales, and can ask them a question or two at the end. Offline, the customer screen stops updating.
