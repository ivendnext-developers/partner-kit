---
id: promotion-by-store-group
title: A promotion or coupon for a group of stores
area: prices
topic: promotions
asks: Run a promotion in one region or one format, and have a new store pick up its region's promotions and coupons by itself
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/store_groups.md
sample: samples/s84_store_groups
request: -
verified: run 2026-12-24 · on our version 16 bench (S84)
related: prices-promotions-coupons, coupon-on-parent-group
---
## What you build
iVendNext lists a promotion's and a coupon's stores one row each. The sample adds groups of stores, a field that picks them on a promotion or a coupon, and a service on the event feed that keeps the rows equal to the groups' stores. A store that joins or leaves a group joins or leaves every promotion and coupon that names it.

## Limits
- The stores arrive within a few minutes of the save, not with it.
- One store of a group cannot be left out on one promotion: pick a group without it.
- A till that is offline uses the stores it had when it last connected.

## Tell the customer
Name your groups of stores once and pick them on a promotion or a coupon. When a store opens, closes or moves region, change its group, and every promotion and coupon of that group follows.
