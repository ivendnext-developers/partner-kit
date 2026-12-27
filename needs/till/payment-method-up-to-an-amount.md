---
id: payment-method-up-to-an-amount
title: A payment method that pays only up to an amount
area: till
topic: payment
asks: A payment method that pays at most so much on one sale (a cap, a maximum per bill): vouchers or a meal card up to 100, cash up to a limit
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: minimum-sale-before-loyalty, payment-methods-for-sale, split-payment
answer: standard
verified: run on a sandbox 2026-12-27 · release 26.12.0 (POS 3.0.0.791) through the till's own calls: with *Max Amount* 5.00 on cash, a cash payment of 20.67 was refused in the card's words and one of 4.34 went through. Read in the code: orders' advances and refunds
---
## What you build
A setting in iVendNext Desk: *Max Amount* on the payment method (Mode of Payment, *Retail* tab). The till refuses a payment over it, *For Mode : Cash maximum amount should be 5.0*, and the rest is paid another way.

## Limits
- One figure for the method at every store, added up over the sale.
- Not applied to an order's advance or to a refund.
- *Min Amount* beside it sets a least (the card *minimum-sale-before-loyalty*).
- A limit by customer, item or time of day is a rule of your own (the card *payment-methods-for-sale*).
- With no connection: not read. Not enough by itself for a legal ceiling on cash.

## Tell the customer
Each payment method can have a most it pays on one sale at a connected till; the till asks for the rest another way.
