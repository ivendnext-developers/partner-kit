---
id: coupon-uses-per-store
title: A coupon used at most so many times in each store
area: till
topic: payment
asks: A coupon can be redeemed only so many times in a store
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/configure_no_code.md
sample: none
request: -
answer: standard
verified: run on a sandbox 2026-12-27 · release 26.12.0 (POS 3.0.0.791) through the till's own calls: a coupon with a limit of 1 took 10% off the store's first sale that carried it; on the second the till answered *Coupon has reached its maximum redemption limit.* and the sale was charged in full. Read in the code: what is counted, and offline
related: coupon-sale-needed-per-use, prices-promotions-coupons
---
## What you build
A setting in iVendNext Desk, no app. On the **Coupon**, set *Maximum Redemption Count Per Store*: once that many of the store's sales carry the coupon, the till refuses it with *Coupon has reached its maximum redemption limit.* when the cashier applies it, and the sale goes on without the discount. 0 is no limit.

## Limits
- Counted per store, over the store's sales, orders and delivery sales that carry the coupon. A held or voided sale is not counted; a canceled or returned one still is.
- Offline, the till takes no coupons unless Retail Setting's *Take Coupons Offline* is on. With it on, this limit is not checked offline: a use over the limit keeps its discount when the sale reaches iVendNext (read, not run).
- A cap on every store together, or per customer, is not this setting (one use per customer is the Coupon's *Apply Once Per Customer*, hidden on its form until shown with *Customize Form*).

## Tell the customer
While its tills are connected, each store stops a coupon once it has been used the number of times you set.
