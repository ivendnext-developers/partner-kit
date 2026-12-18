---
id: own-payment-connector
title: A card or mobile-money provider we do not connect
area: integrations
topic: payments-and-fiscal
asks: Take card or mobile-money payments through our own provider
status: ready-with-limits
door: payment-connector
blocked-by: -
recipe: recipes/payment_connector.md
sample: none
request: -
app: ivendnext_pay_remote = Partner payment gateways
verified: read 2026-12-18 · the recipe, and release 26.12.0's notes (Payments Core 3.0.0: a provider's app goes live only after our conformance kit, with its signed certificate); not run on a site
---
## What you build
Your payment connector on the gateway contract `paygw/1`.

## Limits
- Certified by our conformance kit before it takes a payment.

## Tell the customer
The provider is connected once its connector passes our certification.
