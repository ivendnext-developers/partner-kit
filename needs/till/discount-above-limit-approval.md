---
id: discount-above-limit-approval
title: A discount above a limit needs a manager
area: till
topic: manager-approvals
asks: A discount above a set limit needs a manager's approval
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release (the till's discount ladder and the engine's Retail Permission); not run on a site
---
## What you build
A setting in iVendNext Desk: each Retail Permission's *Maximum Item Discount(%)* and *Maximum Sale Discount(%)* (and, for an open price, its lower and upper limits). Within the limit a discount just applies; beyond it the till sends a request that a manager approves on their own phone, in the approvals list, or in person at the till.

## Limits
- Asked when the cashier enters the discount, not at Pay.
- The approver needs the right to approve overrides.
- An item's own maximum discount cannot be approved past.
- Offline, a discount beyond the limit goes on the sale and waits for a manager when the sale reaches the server (read in the till's code).
- Not run on a site.

## Tell the customer
Each role has its own discount limit; above it, a manager approves on their phone or at the till before the sale goes on.
