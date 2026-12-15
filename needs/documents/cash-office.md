---
id: cash-office
title: Cash office
area: documents
topic: own-records-and-fields
asks: The store's safe, its banking and the hand-over to the cash-in-transit crew, cash audits, and every till close that is over or short explained
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/cash_office.md
sample: samples/s65_cash_office
request: -
verified: 2026-12-10 · bench (two till days, the safe worked out and closed, two reviews, a banking handed over, an audit and its schedule); 2026-12-15 · our test bench (Close the day and Hand over as the clerk's own steps with their conditions, treasury's review sent and accepted, the update keeping three services on)
---
## What you build
A safe day per store and date, a banking with its notes and coins, a cash audit and a variance review, as your manifest's own record types. Three Desk buttons call your service, which reads the retailer's own till days and closes (the floats, the cash movements with a reason the retailer ticked, the cash each cashier counted) and writes the safe's lines and totals, one review per close with a difference, and the banking's notes; closing a day and handing a banking over are your workflow's steps for the people's roles, each with a condition that holds the checks, so the retailer's administrator can change who takes them.

## Limits
- The counts are typed as totals (the safe) and by notes and coins (the banking); a second count by another person is a version of your own.
- Nothing is posted: cash in transit on the ledger, and the bank's confirmation matched to the banking, are versions of your own, and they book money.
- Reopening a closed day does not carry a new count into later days already closed: those are reopened and worked out again in order.
- The tills are unaffected offline; the cash office works in Desk.

## Tell the customer
The safe adds up from your tills' own floats, pick-ups and closes, every till close that is over or short gets a review, and the banking reaches the crew only against a signed receipt.
