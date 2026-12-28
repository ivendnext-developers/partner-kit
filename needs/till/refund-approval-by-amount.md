---
id: refund-approval-by-amount
title: Who approves a refund depends on its amount
area: till
topic: cash-voids-returns
asks: Small refunds by the cashier, larger ones by a manager at the till, the largest by head office before the money goes back
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/refund_rules.md
sample: samples/s51_refund_rules
request: -
verified: run on our test bench 2026-12-28 · refunds a cent below, at and above each limit; in parts of one sale; the workflow's steps as each role, and after a retailer's own change
---
## What you build
Two amounts in a settings record. From the first, a second check answers `approve`, and a manager who is not the cashier signs in at the till. From the second, the refund is refused until a *Refund approval*, your own record with a workflow, is approved in Desk: one step per role, each with its amount. Earlier refunds of the same sale count, so a refund in parts meets the same limits.

## Limits
- The managers who approve at the till are the same for every check on that POS Profile; the roles by amount are the workflow's.
- An exchange counts as a refund of what comes back, an even swap too.
- A return without its sale is never refused for its amount: a manager signs in at the till.
- The two amounts are in one currency; a refund in another is not judged by them.
- Two refunds of one sale open at two tills at the same moment are each judged without the other.
- Offline the till pays no refund.

## Tell the customer
You set the amounts, and you may change who approves what in the workflow. The till tells the cashier which sale and what amount to ask for.
