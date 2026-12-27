---
id: lines-not-scanned-by-cashier
title: Lines keyed in rather than scanned, by cashier
area: reports
topic: reports-and-bi
asks: How many lines each cashier keyed in or picked instead of scanning (manual entry)
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: loss-prevention-cases, report-with-our-own-columns
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
Nothing to build: a saved report in iVendNext Desk. Every till line records whether it was scanned (*Has Item Scanned*). List *POS Invoice* with its lines, keep the lines where it is not ticked, group them by who rang the sale, and save the view.

## Limits
- An item with no barcode always reads as not scanned.
- One scan that joins a line typed earlier marks the whole line scanned.
- To make cashiers scan what they searched for before a sale is held or sent to a till, tick *Scan every line before Hold* on the POS Profile. It does not cover Pay, and nothing at the till refuses a typed code.
- Read in the code of release 26.12.0, not run.

## Tell the customer
You see, cashier by cashier, how many lines were keyed rather than scanned.
