---
id: no-refund-of-discounted-items
title: No refund of an item sold at a discount
area: till
topic: cash-voids-returns
asks: An item sold at a discount, with a coupon or in a promotion is final sale; the till must refuse its refund
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/refund_rules.md
sample: samples/s51_refund_rules
request: -
verified: run on our test bench 2026-12-28 · each kind of discount sold at the till and brought back, with the rule on and off
---
## What you build
Nothing for promotions alone: leave *Refund for promotional Items* off in Retail Setting, and the till refuses their items itself. For every discount, a setting and a service that answers the check on each refund: it reads the returned lines and refuses one that was sold with a line discount, a coupon, a promotion or a share of a discount off the whole sale, naming the item.

## Limits
- A price typed below the list is refused from release 27.1.0 on. On release 26.12.0 the check is not told the list price, so such a line is refunded.
- A lower price on the price list itself is the item's list price: the line is refunded.
- A return without its sale has no sold line to read; the till's own approval for such returns still holds.
- The check cannot tell an exchange from a refund: an exchange of a discounted item is refused too.
- An order or a layaway plan canceled before its goods were handed over is paid back.
- Offline the till pays no refund.

## Tell the customer
Items sold with a line discount, a coupon, a promotion or a discount on the whole sale are not refunded: the till names the item, and the cashier takes it off the return.
