---
id: card-payments-stripe-terminal
title: Card payments at the till on a Stripe Terminal reader
area: integrations
topic: payments-and-fiscal
asks: Take card payments at the till on a Stripe Terminal reader
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: none
sample: none
request: -
app: ivendnext_pay_stripe_terminal = Card payments on Stripe Terminal
related: own-payment-connector
verified: read 2026-12-13 · the App library's Card payments on Stripe Terminal card; not run on a site
---
## What you build
Our Stripe Terminal app, an App library app sold by key, on the iVendNext payments platform. The reader is connected over the internet, with no driver on the till's device; every payment is recorded in iVendNext and can be recovered if the connection drops mid-payment.

## Limits
- Needs the customer's own Stripe account and a Stripe Terminal reader, in one of the countries the app's card lists.
- The payment account's currency must match the Stripe account's country.
- A user with the Payment Approver role takes it live; the till's POS Profile needs the new payment method and Credit Card.
- Card payments on sales at the iVendNext POS only.

## Tell the customer
Card payments at your tills go through your own Stripe Terminal readers, and each one is recorded against its sale.
