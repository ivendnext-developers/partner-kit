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
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): a sale with one line scanned and one picked listed the picked line only, and the count of lines not scanned came out by cashier, as the store manager
---
## What you build
Nothing to build: a saved report in iVendNext Desk. Every till line records whether it was scanned (*Has Item Scanned*). List *POS Invoice* with its lines, keep the lines where it is not ticked, group them by who rang the sale, and save the view.

## Limits
- An item with no barcode always reads as not scanned.
- One scan that joins a line typed earlier marks the whole line scanned.
- To make cashiers scan what they searched for before a sale is held or sent to a till, tick *Scan every line before Hold* on the POS Profile. It does not cover Pay, and nothing at the till refuses a typed code.

## Tell the customer
You see, cashier by cashier, how many lines were keyed rather than scanned.
