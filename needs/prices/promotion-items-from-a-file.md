---
id: promotion-items-from-a-file
title: A large promotion loaded from a file
area: prices
topic: promotions
asks: Load a big promotion from a spreadsheet: hundreds of items, their prices and the stores
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: prices-promotions-coupons, offer-approved-before-it-goes-live
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): a file with one promotion of 30 items, one store and seven days loaded in one go; the same file with no weekday rows was refused
---
## What you build
Nothing to build: *Data Import* in iVendNext Desk loads promotions with their item rows, once an administrator ticks *Allow Import (via Data Import Tool)* for *Promotion Bonus Buys Master* in *Customize Form*. Prices load the same way, as *Item Price* rows with their unit and dates.

## Limits
- Each promotion in the file needs its seven weekday rows under *Duration* and at least one store, or it is refused (*Missing day in Promotion applicability.*): the form fills the days in, a file does not.
- Fill *Buy Items* and *Get Items* both, or neither. Where the offer is on any one of the items, *Mandatory* is 0 on each and *Get Optional Count* is 1.
- A promotion loaded is live at once unless the file sets *Active* to 0 (the card *offer-approved-before-it-goes-live*).
- A System Manager runs the import.
- The upload button on a table inside the form is not shown on a promotion as shipped.
- Thirty items were loaded, not thousands: load a small file first.

## Tell the customer
Your administrator loads promotions and price changes from a file instead of typing each line; a file of your size is tried first.
