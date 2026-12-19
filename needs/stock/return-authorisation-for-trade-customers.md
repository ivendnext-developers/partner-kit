---
id: return-authorisation-for-trade-customers
title: A return number for a trade customer before the goods come back
area: stock
topic: moves-and-orders
asks: Customer service agrees a trade customer's return and gives them a number; the warehouse books exactly that return when the goods arrive
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: return-with-or-without-the-receipt, returns-by-reason
verified: run on our test bench 2026-12-19 · POS 2.1.0.0 on v16 · a draft return saved by a Sales User, listed and submitted by a Stock User, the stock back, a return past what was left refused; the same code read in release 26.12.0
---
## What you build
Nothing to build. Two steps in iVendNext Desk:
1. **Agree the return.** Customer service opens the customer's delivery note, **Create**, **Sales Return**, sets the agreed quantities (a return's quantities are negative) and saves it without submitting. The draft's number is the return number to give the customer.
2. **The list of returns to expect.** Once, a System Manager opens the Delivery Note report view, filters *Is Return* = Yes and *Document Status* = Draft, and saves it (**Save As**).

When the goods arrive, the receiver opens that draft, checks the boxes against its lines and submits it: the stock comes back.

## Limits
- A draft has no end date and no approver of its own: it waits until someone submits or deletes it. Delete the ones the customer never sent.
- A return is never more than what was delivered and not yet returned: *Cannot return more than ⟨qty⟩ for Item ⟨item⟩*.
- Nothing stops the warehouse booking a return with no draft (goods that arrive unannounced).
- Customer service needs the Sales User role; the receiver needs Stock User to submit.
- The return brings the stock back; the trade customer's credit note is made from the original invoice's own return, in accounts.
- Returns at the till are the till's own (the card *return-with-or-without-the-receipt*).

## Tell the customer
Customer service gives the trade customer a return number before the goods come back, and the warehouse books exactly that return when they arrive.
