---
id: store-expenses-over-a-limit
title: Store expenses paid from the till, reviewed against a limit
area: documents
topic: own-records-and-fields
asks: Each store's expenses paid out of the till drawer added up against the store's limit, a reason asked when they go over, and a weekly list of the days over the limit for finance
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/cash_office.md
sample: samples/s65_cash_office
request: -
verified: 2026-12-15 · laptop (72 tests, 48 of 48 canaries RED) · our test bench (a till expense of 150 against a store limit of 100, the reason asked before Close the day, the update from the listed version keeping its three services on)
---
## What you build
Your service, at the safe day's work-out, reads the till's own store expenses of that day's till days (one line each: its type, amount and who paid it out) and writes their total on the safe day, against a limit the retailer sets on each store. Over the limit, the workflow's *Close* step waits for a reason; a saved report lists the days that went over.

## Limits
- The limit is a store's total for a safe day, not one per expense type: a limit by type is a version of your own.
- An expense has no receipt field in iVendNext, so a missing receipt cannot be flagged, and an expense is final when it is paid, so there is nothing to retire late.
- The app books nothing: the till's expense already posted to the ledger.

## Tell the customer
Each day the cash office sees what the tills paid out for expenses against the store's limit, the store says why when it goes over, and finance reads the days over the limit in one list each week.
