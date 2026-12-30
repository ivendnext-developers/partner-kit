---
id: coupon-or-loyalty-cap
title: A cap on what a coupon or a loyalty points balance may pay
area: till
topic: payment
asks: A coupon or a loyalty points balance pays no more than part of the sale
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/rule_guard.md
sample: samples/s18_rule_guard
request: -
app: none
verified: read 2026-12-27 · the coupon and check code in release 26.12.0 (POS 3.0.0.791), the help site's *Loyalty Level* and *Payment method rules*, and the check before payment's contract; not run on a site
related: coupon-sale-needed-per-use, minimum-sale-before-loyalty
---
## What you build
Your service answers the check before payment and refuses, or leaves out the payment method, when the coupon or balance would pay over the cap. For a wallet you run yourself, the wallet's own answer carries the cap (the card *store-wallet-at-till*).

**Configure first for loyalty points:** the Loyalty Level's *Maximum Redemption Percent Allowed Per Transaction* (help site, *Loyalty Level*) caps the share of a customer's loyalty points balance one sale may use, and the till keeps a redemption within it. Build a check only for a coupon's cap, or a loyalty cap that setting cannot say (a share of the sale itself).

## Limits
- Answered when the cashier presses Checkout; a coupon also as it is entered (on release 26.12.0 only with a named customer on the sale; from 27.1.0 always).
- This refuses; it does not trim the discount. A percentage off up to a maximum amount is the card *percentage-off-up-to-an-amount*, and the Coupon has no field for a maximum.

## Tell the customer
When a coupon or a loyalty balance would pay more than the agreed share, the till refuses it and says why; the cashier takes the coupon off, or redeems fewer loyalty points.
