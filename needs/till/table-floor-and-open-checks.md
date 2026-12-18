---
id: table-floor-and-open-checks
title: Tables, tabs and open checks on the floor
area: till
topic: till-screen
asks: A floor of tables with open checks every till shares, and bar tabs by name
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: pay-a-table-by-guest, send-to-the-kitchen-by-course-and-station, open-check-from-an-app
verified: read 2026-12-18 · the help site's *Running a service* and *Switch on your restaurant*, and the till's open check code in release 26.12.0 (handing a check to another server); not run on a site
---
## What you build
Settings in iVendNext Desk: *Table Service* on the POS Profile, and a Retail Floor Place for each table. The till's floor shows each table *Free*, *Seated*, *Ordered* or *Paying*, with its guests and server. A check opens on a table or as a tab by name, every till sees it, and it can be moved, merged, split, handed to another server of the store, or printed before payment. Open checks carry over the day's close.

## Limits
- The floor and checks need a connection; offline the till sells only at the counter.
- Each action is its own right: open, print, take payment, move or merge, hand to another server.
- *Refuse the Last Close While Checks Are Open* stops the last close while a table is open.
- Not run on a site.

## Tell the customer
Your servers run every table and tab from any till, and a table's check stays open until it is paid.
