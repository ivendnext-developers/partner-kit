---
id: cash-office
title: Cash office
area: documents
topic: own-records-and-fields
asks: The store's safe, its banking and the hand-over to the cash-in-transit crew, cash audits, every till close that is over or short explained, a cashier's shortage kept as owed until it is paid, and a message to the head cashier when a till holds too much cash
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/cash_office.md
sample: samples/s65_cash_office
request: -
verified: 2026-12-10 · bench (two till days, the safe worked out and closed, two reviews, a banking handed over, an audit and its schedule); 2026-12-15 · our test bench (Close the day and Hand over as the clerk's own steps with their conditions, treasury's review sent and accepted, the update keeping three services on); 2026-12-24 · release 26.12.0 (a till over its Warning Level and its Lock Out Level: the count equal to the till's own warning to the cent, one e-mail and one Desk notification to each person named); 2026-12-27 · our test bench on release 26.12.0 (a shortage kept as owed: fourteen till closes, each figure by hand; the update with a safe day in progress and a review open)
---
## What you build
A safe day per store and date, a banking with its notes and coins, a cash audit and a variance review, as your manifest's own record types. Three Desk buttons call your service, which reads the retailer's own till days and closes (the floats, the cash movements with a reason the retailer ticked, the cash each cashier counted) and writes the safe's lines and totals, one review per close with a difference, and the banking's notes; closing a day and handing a banking over are your workflow's steps for the people's roles, each with a condition that holds the checks, so the retailer's administrator can change who takes them. A pass every five minutes works out each open till's cash as the till does for its own warning, and tells the people the store names, once each time a till goes over its limit.

## Limits
- The counts are typed as totals (the safe) and by notes and coins (the banking); a second count by another person is a version of your own.
- Nothing is posted: cash in transit on the ledger, and the bank's confirmation matched to the banking, are versions of your own, and they book money.
- Reopening a closed day does not carry a new count into later days already closed: those are reopened and worked out again in order.
- A cash limit alert comes up to five minutes after the sale, and for a till with no connection once its sales are sent.
- The tills are unaffected offline; the cash office works in Desk.

## Tell the customer
The safe adds up from your tills' own floats, pick-ups and closes, every till close that is over or short gets a review, the people you name hear when a till holds too much cash, and the banking reaches the crew only against a signed receipt.
