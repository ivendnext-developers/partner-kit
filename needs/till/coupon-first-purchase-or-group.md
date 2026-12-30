---
id: coupon-first-purchase-or-group
title: A coupon for a first purchase only, or for one customer group
area: till
topic: payment
asks: A coupon only a new customer may use, or only customers of one group
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/coupon_rules.md
sample: samples/s32_coupon_rules
request: -
verified: 2026-10-18 · bench · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
related: coupon-sale-needed-per-use, coupon-for-a-customer-list
---
## What you build
**For one customer group, a setting may do:** with few groups, list the others in the coupon's *Coupon Exclusion List* and build nothing (it matches a group exactly; read, not run).

**For a first purchase, or many groups:** your service answers the check before payment. iVendNext keeps one rule per coupon; the service refuses the coupon when the sale's customer has bought before (a first-purchase coupon) or is not in the coupon's customer group.

## Limits
- With a customer on the sale, the till asks as soon as the coupon is entered; without one, on release 26.12.0 when the customer is added, and from 27.1.0 as the coupon is entered too; and at Checkout in any case.
- Offline, the till takes no coupon, unless Retail Setting's *Take Coupons Offline* is on: then it takes a coupon of a percentage off, unchecked, and the sale is on *Sales to review* when it syncs.
- The check runs on every sale the till takes payment for: a parked sale when a till pays it, and a layaway plan or an order at placement, before its deposit. An account collection is not checked; a sale booked outside the till is refused.
- The count is taken at the check: a sale for the same customer booked after the check and before the money is not seen.
- A customer group matches exactly: a group under it is not the same group.
- The app's user needs a plain read on the retailer's sales and no User Permissions, or a returning customer can pass as new.

## Tell the customer
A restricted coupon is refused with the reason, when it is entered or at Checkout, and the sale goes on without it.
