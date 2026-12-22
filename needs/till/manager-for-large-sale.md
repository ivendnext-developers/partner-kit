---
id: manager-for-large-sale
title: A manager's approval for a large sale
area: till
topic: manager-approvals
asks: A manager must approve a sale over a set amount
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/till_guard.md
sample: samples/s23_till_guard
request: -
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791), our listed app Till guard rules 1.3.4 through the till's own check before payment: at a limit of 400, a sale of 447 asked for a manager, refused the cashier's own sign-in and took the manager's
popular: yes
---
## What you build
Our listed app Till guard rules (free) has it as a setting, *Sales of this amount or more need a manager*. In an app of your own, your service answers the check before payment with `approve` when the sale is over the amount; the till asks a manager before it takes payment.

## Limits
- Answered when the cashier presses Checkout, not when the line is entered.
- A manager who is not the cashier signs in on the till to approve, with *May Approve a Partner's Check* on their Retail Permission: a cashier's own approval was refused (run). Approval by e-mail has no door.
- If our app's service does not answer, or the till is offline, the sale goes on unchecked and is flagged for review: no manager is asked.

## Tell the customer
A sale over the amount waits at Pay until a manager signs in on the till and approves it. An offline till does not ask.
