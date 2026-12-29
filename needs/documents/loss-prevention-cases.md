---
id: loss-prevention-cases
title: Loss prevention
area: documents
topic: own-records-and-fields
asks: Refunds, items and whole sales voided, discounts, typed prices and no-sale drawer opens scored by cashier, till and store into cases followed to a finding, with the CCTV, alarm or EAS system's events and clips in the same place; stock losses from counts and write-offs by store and reason
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/loss_prevention.md
sample: samples/s67_loss_prevention
request: -
verified: 2026-12-29 · bench (money given back each way a till gives it, each at the amount worked out by hand; three refunds and a no-sale drawer open by one cashier in a shift opening a case with its four events and score, a CCTV event written over the record API landing on it with its clip, the case closed with its finding, and Open a case on a sale)
---
## What you build
Rules, events and cases as your manifest's own record types. Your service's schedule reads the till's records after the sale (returns, goods taken back with no sale, money paid back on orders, the void lines in a sale's remarks, manual discounts, typed prices, the drawer log, approval requests, sales voided whole, reprints, items given free, loyalty points), writes one event each, and opens or adds to a case for the cashier, till, store or customer that meets a rule, with its score. An outside security system writes its own events over the record API with the clip's address. A Desk button on a sale opens a case by hand. Once a night it reads the stock counts and write-offs of two months into a report and a dashboard, by store and reason.

## Limits
- Events are read on the next pass, after the sale: nothing is stopped at the till.
- Whole sales voided are counted with their amount only while the retailer keeps them (*Save Voided Transaction* in Retail Setting).
- A stock loss posted today shows tomorrow.
- The example rules come switched off: the retailer sets the numbers first.
- The case board is Desk's list of cases, sorted by score.

## Tell the customer
Every exception at every till is scored the same way, the patterns that matter open a case with an owner, the video clip sits on the case, and each case is closed with what was found. Finance sees what each store lost in stock last month, and why.
