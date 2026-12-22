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
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
A setting in iVendNext Desk: each Retail Permission's *Maximum Item Discount(%)* and *Maximum Sale Discount(%)* (and, for an open price, its lower and upper limits). Within the limit a discount just applies; beyond it the till sends a request that a manager approves on their own phone, in the approvals list, or in person at the till.

## Limits
- A single discount is asked about when the cashier enters it; the total of the discounts, when the sale is completed.
- The approver needs the right to approve overrides.
- Markdowns, coupons, typed prices, the whole-sale discount and the staff rate together (not promotions) have a limit of their own, *Cumulative Discount Threshold (%)* in Retail Setting (15% unless you change it; a POS Profile can have its own): above it a manager is asked too, though each discount is within the role's limit. The staff rate is left out when *Staff Discount Counts Toward Threshold* is off.
- An item's own maximum discount cannot be approved past.
- Offline, a discount beyond the limit goes on the sale and waits for a manager when the sale reaches the server (read in the till's code).
- Not run on a site.

## Tell the customer
Each role has its own discount limit; above it, a manager approves on their phone or at the till before the sale goes on.
