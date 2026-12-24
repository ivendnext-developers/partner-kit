---
id: coupon-results
title: What a coupon did
area: prices
topic: promotions
asks: See how many of the coupons the tills gave out came back, what the sales with them were worth and what the coupon took off, in total and by store
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/supplier_funding.md
sample: samples/s70_supplier_funding
request: -
verified: 2026-12-24 · our test bench (nineteen kinds of till sale at two stores, every figure worked by hand to the cent: a coupon on three lines, orders changed, cancelled and handed over, goods back, two coupons on one sale, coupons given out, used, taken back and spent on a cancelled sale) · laptop (166 tests, 150 of 150 canaries RED)
---
## What you build
A record with a coupon and two dates, and a Desk button. The service counts the sales that carry the coupon, never the marks in the Coupon Ledger, which a return and a cancelled sale also leave. It writes the uses, the sales before tax, what the coupon took off, the same by store, and what became of the coupons that the tills gave out in those days.

## Limits
- *Given out* and the share are of the coupons that the tills gave out, each with its serial number. A coupon that was mailed or printed, or one that anyone may use, has its uses, sales and cost only.
- A result holds 10,000 sales at most: ask for fewer days, and add the weeks up. It follows 20,000 given-out coupons at most; past that there is no share.
- No lift and no margin: the promotion that gave the coupon out has those.

## Tell the customer
After a campaign, one press shows how many of the coupons came back, what those sales were worth and what the coupon took off, store by store.
