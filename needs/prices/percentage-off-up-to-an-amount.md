---
id: percentage-off-up-to-an-amount
title: A percentage off, up to a maximum amount
area: prices
topic: promotions
asks: Twenty percent off the whole bill, but never more than 50 off: a discount cap, a capped percentage, up to an amount
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: prices-promotions-coupons, discount-by-payment-method, coupon-or-loyalty-cap
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
Two promotions on the whole sale in iVendNext Desk (*Promotions (Bonus Buys)*), each with no *Buy Items* and no *Get Items*. One gives the percentage: *Discount Type* Percent, *Discount* 20. The other gives the most: *Discount Type* Amount, *Discount* 50, *Minimum Bill Amount* 250, because 20% of 250 is 50. In *Promotion Bonus Buys Hierarchy* drag the amount above the percentage and save. A sale takes the first of the two it reaches: 20% below 250, and 50 from 250 up. Where tax is added on top of prices, set the POS Profile's *Apply Discount On* to *Net Total*: as shipped it is *Grand Total*, and the most can be passed.

## Limits
- A promotion has no field for a most: these are two records, kept alike in their dates, stores, weekdays and exclusions.
- It caps the discount on the whole sale, not on one item or group. Promotions on items still apply beside it, and a sale takes one whole-sale promotion only.
- The 250 is judged on prices before tax. Left on *Grand Total*, a sale of 249 with 10% tax on top gets 54.78 off.
- The Hierarchy page lists 20 active promotions: with more than that, a new one may not show there to be moved.
- A promotion added later can sort above both until the Hierarchy is saved again.
- A most on the discount for paying a certain way is its own setting (the card *discount-by-payment-method*). A coupon has no most (the card *coupon-or-loyalty-cap*).
- Read in the code of release 26.12.0, not run: ring a sale on each side of the 250 first.

## Tell the customer
A percentage off the whole bill with a most you set, built as two offers; it is tried with your tax set-up before it goes live.
