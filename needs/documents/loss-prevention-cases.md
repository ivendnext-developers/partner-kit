---
id: loss-prevention-cases
title: Loss-prevention cases
area: documents
topic: own-records-and-fields
asks: Refunds, voids, discounts, typed prices and no-sale drawer opens scored by cashier, till and store into cases followed to a finding, with the CCTV, alarm or EAS system's events and clips in the same place
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/loss_prevention.md
sample: samples/s67_loss_prevention
request: -
verified: 2026-12-10 · bench (three refunds and a no-sale drawer open by one cashier in a shift opening a case with its four events and score, a CCTV event written over the record API landing on it with its clip, the case closed with its finding, and Open a case on a sale)
---
## What you build
Rules, events and cases as your manifest's own record types. Your service's schedule reads the till's records after the sale (returns, the void lines in a sale's remarks, manual discounts, typed prices, the drawer log, approval requests, loyalty redemptions), writes one event each, and opens or adds to a case for the cashier, till, store or customer that meets a rule, with its score. An outside security system writes its own events over the record API with the clip's address. A Desk button on a sale opens a case by hand.

## Limits
- Events are read on the next pass, after the sale: nothing is stopped at the till.
- The example rules come switched off: the retailer sets the numbers first.
- The case board is Desk's list of cases, sorted by score.

## Tell the customer
Every exception at every till is scored the same way, the patterns that matter open a case with an owner, the video clip sits on the case, and each case is closed with what was found.
