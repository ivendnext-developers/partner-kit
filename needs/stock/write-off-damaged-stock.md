---
id: write-off-damaged-stock
title: Damaged or lost stock written off
area: stock
topic: handheld-and-scanning
asks: Take damaged, expired or missing stock out of a store, with the reason
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
app: ivendnext_handheld = iVendNext Handheld
verified: read 2026-12-13 · the help site's *Move stock* and Handheld's code in the December release; not run on a site · read 2026-12-18: release 26.12.0's notes (the lines marked 26.12.0, not run)
---
## What you build
Nothing to build: on iVendNext Handheld, *Issue* takes stock out for damage, shrinkage or internal use: scan each item, add the reason under *Comments*, and save. In Desk it is a stock entry of type Material Issue, which the back office sees.

## Limits
- In iVendNext Desk, a stock entry of type *Write-off (damaged)* books damaged stock out in one choice; on Handheld a wrong issue comes back at the value it left at (release 26.12.0).
- Posting needs a connection.
- A serial or lot item asks for its numbers.
- Not run on a site.

## Tell the customer
Store staff write off damaged or missing stock by scanning it on a handheld, with the reason.
