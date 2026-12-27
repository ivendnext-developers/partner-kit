---
id: stamp-card
title: A stamp card that customers swap for a reward
area: customers
topic: loyalty-and-wallets
asks: A stamp for each amount spent in a sale, or for each few units of some goods, collected until a date and swapped at set steps for half price on a product or an amount off, with a page where the customer sees the stamps held
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/stamp_cards.md
sample: samples/s97_stamp_cards
request: -
related: voucher-for-the-next-visit, loyalty-ours, lucky-draw
verified: 2026-12-27 · bench
---
## What you build
A campaign record in iVendNext Desk and a service that answers the check before payment, a till key, the line after payment and a page for the customer. The customer's own till sales are the stamps and the retailer's coupon is the reward, so your service stores nothing and never sends an amount.

## Limits
- It needs release 27.1.0.
- Till sales to a named customer only.
- A till the check does not serve takes a reward's code as a plain coupon, and so does one while your service is down: the sale is listed for review.
- The reward is taken on a sale. A voucher to carry away is the retailer's own promotion (card *voucher-for-the-next-visit*).
- For paper stickers with numbers, use the voucher that iVendNext issues for a spend and keeps by its serial number.
- With no other loyalty program, iVendNext Loyalty does part of this by set-up: customers earn until a date, and spend what they earned as money until a later one.

## Tell the customer
You choose what a stamp takes, the days, the goods and the rewards. The till says what each sale gave and lets a reward through only for a customer who holds the stamps. A return takes its stamps back by itself.
