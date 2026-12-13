---
id: cash-in-cash-out-and-expenses
title: Cash paid in, taken out or spent on an expense from the drawer, with a reason
area: till
topic: cash-voids-returns
asks: Record cash put in the drawer, taken out or paid for a store expense, with a reason
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: loss-prevention-cases
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
Cash in, cash out and expense at the till, each on the open day, with a reason from the store's reason codes.

## Limits
- Needs an open day on a till with a drawer, and a connection.
- Each needs the cashier's *Cash In*, *Cash Out* or *Expense* right, or a manager's approval in person.
- A reason is required when Retail Setting asks for one (*Reason Code Required*).
- An expense needs the store to have a cost centre; cash out cannot take more than the drawer holds.
- Every drawer opening is logged (the card *loss-prevention-cases*).

## Tell the customer
Cashiers record cash put in, taken out and spent on expenses, each with a reason, and the day's close counts it.
