---
id: coupon-for-a-customer-list
title: A code that works only for the customers you sent it to, once each
area: till
topic: payment
asks: We mail a code to a list of customers, and only they may use it, once each
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/coupon_rules.md
sample: samples/s32_coupon_rules
request: -
verified: 2026-12-28 · bench · a code for a list, once each, through the till's own calls, every case as worked out by hand; a changed order as release 27.1.0 asks it, and as 26.12.0 does
related: coupon-first-purchase-or-group, coupon-uses-per-store
---
## What you build
The list is a segment of the app *Customer segments* (sample S79). Your service answers the check before payment: iVendNext keeps one rule per coupon, with the segment's name and a tick for *Once for each customer*, and the service refuses the code for a customer who is not on that list, or whose earlier sale or order carries it. It asks how many members match, never who they are.

## Limits
- While a segment is Active, customers join and leave it: pause it on the day the code goes out.
- One code for the whole list, not a number for each person: whoever is on the list can use it.
- The administrator gives the app's role *Read* on *Segment member*. Without it nothing can be judged, and the retailer's *When the service is down* decides.
- Offline, the till takes no coupon, unless Retail Setting's *Take Coupons Offline* is on: then it takes a percentage off, unchecked. Make such a code an amount off.
- Two tills that take one customer's code in the same seconds can both let it through.
- On release 26.12.0 a change to an order that carries a once-each code is refused: cancel the order and place it again, with the code. From 27.1.0 a change goes through.
- The till's exchange screen takes no coupon. A swap for the same article keeps the discount the first one was bought with, unless the store chose *Today's price*.

## Tell the customer
A code you send to a list works for that list only, once each. The till says why it refuses one, and the cashier removes it and goes on.
