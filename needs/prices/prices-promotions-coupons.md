---
id: prices-promotions-coupons
title: Prices, promotions and coupons
area: prices
topic: promotions
asks: Our prices, promotions and coupons, with buy-two-get-one deals, birthday offers, seasonal sales and happy hours
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/configure_no_code.md
sample: none
request: -
verified: read 2026-12-13 · the help site's industry pages (grocery, fashion, beauty, liquor, restaurant), the engine's promotion record and the till's code in the December release; not run on a site
---
## What you build
Set up in iVendNext Desk: price lists, promotions and coupons. No code.

A promotion is *Bonus Buys* or *Fixed Price*. Its buy and get rows name items or item groups, with a percent or an amount off, or a fixed price for the set (2 for $5). It can add a gift, ask a minimum spend, and run between two dates (a season sale), within hours, and on chosen weekdays with their own hours (a happy hour). It can be limited to some stores, to a customer's birthday or anniversary (the day, week or month, or days around it), to once per customer, or to a number of uses per store.

## Limits
- Combined discounts follow the promotion rules.
- Offline, the till prices promotions from a copy up to 7 days old, and takes coupons only with Retail Setting *Take Coupons Offline* on. Promotions with a birthday or anniversary, once per customer, or a cap per store are not given offline.
- A birthday or anniversary offer needs a named customer with that date on their record, which iVendNext Loyalty brings (the card *birthday-offer*).
- A new selling Pricing Rule cannot be saved: offers are set up as promotions.
- A coupon or promotion row naming a parent item group matches only items placed directly in it. An outside app can write a coupon's get rows and a promotion's exclusion rows out as the child groups: the card *coupon-on-parent-group*.
- Not run on a site.

## Tell the customer
Prices, promotions and coupons are set up in iVendNext: multi-buys, buy one get one, fixed prices for a set, a minimum spend, season dates, hours and weekdays, stores and birthday offers; how discounts combine follows its promotion rules.
