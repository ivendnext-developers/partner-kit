---
id: prices-promotions-coupons
title: Prices, promotions and coupons
area: prices
topic: promotions
asks: Our prices, promotions and coupons
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/configure_no_code.md
sample: none
request: -
verified: carried 2026-10-15 · not re-run; the offline line read 2026-12-13 in the till's code in the December release
---
## What you build
Set up in iVendNext Desk: price lists, promotions and coupons. No code.

## Limits
- Combined discounts follow the promotion rules.
- Offline, the till prices promotions from a copy up to 7 days old, and takes coupons only with Retail Setting *Take Coupons Offline* on.
- A coupon or promotion row naming a parent item group matches only items placed directly in it. An outside app can write a coupon's get rows and a promotion's exclusion rows out as the child groups: the card *coupon-on-parent-group*.

## Tell the customer
Prices, promotions and coupons are set up in iVendNext; how discounts combine follows its promotion rules.
