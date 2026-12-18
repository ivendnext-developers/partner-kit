---
id: store-wallet-at-till
title: Store credit or a wallet balance spent at the till
area: customers
topic: loyalty-and-wallets
asks: Customers spend a store credit or a balance our service keeps at the till
status: ready-with-limits
door: wallet
blocked-by: -
recipe: recipes/wallet.md
sample: samples/s22_customer_loyalty
request: -
app: none
verified: read 2026-12-13 · the till's and the engine's code in the December release (the wallet payment method and store credit); not run on a site · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
popular: yes
---
## What you build
Your service keeps the balance; the till asks it what this sale may use, takes it as a payment method, and gives it back to the same wallet on a return. Store credit itself needs no partner: it is the till's own tender (a gift-card item with *Use as Store Credit*), made by a refund or an exchange and spent at any store.

## Limits
- Online only: neither a wallet nor store credit is offered on an offline till.
- The wallet payment method needs our Payments Core app on the site, in every release from 26.12.0 (not run).
- When your service is down, the till says it did not answer and the cashier takes another payment.
- Cash back earned by our Customer-owned loyalty app is not spent at the till yet.

## Tell the customer
Customers pay with store credit, or with a balance your service keeps, at the till while it is online; a return gives the money back to the same place.
