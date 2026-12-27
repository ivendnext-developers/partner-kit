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
verified: run on a sandbox 2026-12-27 · release 26.12.0 (POS 3.0.0.791) through the till's own calls: a cash out and a drawer opened with no sale each wrote a drawer log row, and six cash sales and payments wrote none; a cash out brought a till back under its cash limit. The rest read in the December release's code on 2026-12-13
---
## What you build
Cash in, cash out and expense at the till, each on the open day, with a reason from the store's reason codes.

## Limits
- Needs an open day on a till with a drawer, and a connection.
- Each needs the cashier's *Cash In*, *Cash Out* or *Expense* right, or a manager's approval in person.
- A reason is required when Retail Setting asks for one (*Reason Code Required*).
- An expense needs the store to have a cost centre; cash out cannot take more than the drawer holds.
- Cash in, cash out, an expense and a drawer opened with no sale are each logged (the card *loss-prevention-cases*). A drawer that opens for a sale, a refund or a payment is not: the sale or payment is its record.
- A till can warn, and then refuse cash, once its drawer holds too much: cash out is what clears it (the card *cash-limit-on-a-till*, with its limit on release 26.12.0).

## Tell the customer
Cashiers record cash put in, taken out and spent on expenses, each with a reason, and the day's close counts it.
