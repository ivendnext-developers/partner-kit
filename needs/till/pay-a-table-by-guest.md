---
id: pay-a-table-by-guest
title: A table's bill split by guest
area: till
topic: payment
asks: Each guest at a table pays for their own dishes, with their own tip
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: table-floor-and-open-checks, tips-at-pay
verified: read 2026-12-13 · the help site's *Running a service* and the till's code in the December release; not run on a site
---
## What you build
Nothing to build once table service is on (the card *table-floor-and-open-checks*): give each line a guest, then *Pay by guest* lists each guest's share. A share is its own sale, priced on its own with its own tip and tax, and the check stays open for the rest. Two tills can take two shares at once. *Pay this one separately* pays only marked lines.

## Limits
- A coupon takes money off only the lines of the share it covers.
- Needs a connection.
- Not run on a site.

## Tell the customer
Each guest pays their own share of the table, with their own tip, while the rest of the table stays open.
