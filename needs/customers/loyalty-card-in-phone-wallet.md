---
id: loyalty-card-in-phone-wallet
title: The loyalty card in the customer's phone wallet
area: customers
topic: loyalty-and-wallets
asks: Our members keep their loyalty card in Apple Wallet or Google Wallet, and the cashier scans it
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/loyalty_wallet_card.md
sample: samples/s92_loyalty_wallet_card
request: -
related: loyalty-ours, loyalty-provider, customer-consent
verified: 2026-12-24 · laptop tests with every canary RED · our test bench, v16 (cards sent, scanned at the till, replaced and taken back; an update of the site; the till's erase; consent); both signatures checked by openssl; no real Apple or Google account
---
## What you build
Two fields on the customer, a settings screen, a button and a service with one public page. Each loyalty member with an e-mail address gets one mail from the retailer, whose link opens a page with *Add to Apple Wallet* and *Add to Google Wallet*. The card holds the programme's name and a random number as a QR code, and nothing else about the member. The till finds the member by that number.

A store manager replaces a lost card with one press, and the earlier card stops at the till at once. A customer who is erased or leaves the programme loses the card.

## Limits
- The card does not scan while the till is offline, nor for up to 15 minutes after an update of the site.
- The cashier scans the card before the payment: scanned on a finished sale, it starts the next one with that member.
- The retailer needs Apple and Google accounts of its own, and a scanner that reads QR codes or a till with a camera.
- A card on a phone never changes, so it shows no balance and no level.
- It needs iVendNext Loyalty.

## Tell the customer
Your members keep their card on the phone they always carry. The cashier scans it, the member is on the sale, and nothing personal is on the card.
