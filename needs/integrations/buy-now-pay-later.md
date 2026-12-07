---
id: buy-now-pay-later
title: Buy now, pay later at the till
area: integrations
topic: payments-and-fiscal
asks: Customers pay with a buy-now-pay-later provider
status: ready-with-limits
door: payment-connector
blocked-by: -
recipe: recipes/payment_connector.md
sample: none
request: -
verified: 2026-12-07 · read against the recipe and the connector contract's pay-later profile · not walked at a till
---
## What you build
Your payment connector for the provider (Tamara and Tabby are such providers), on the gateway contract `paygw/1`, as a push connector for pay-later (rail `card_not_present`): the customer approves on their own phone, your connector answers `pending`, and when the provider settles it your connector calls the retailer's iVendNext with a signed callback (iVendNext also asks `status` until it knows, so a lost callback does not lose the payment).

## Limits
- Certified by our conformance kit before it takes a payment.
- A pay-later connector declares reverse only, with no refund call (`supports_refund: false`): iVendNext cannot send a refund to the provider.
- The till refuses this method for a sale whose customer has no mobile number or e-mail on record.
- The pay-later profile passes the payments team's own kit tests; it has not been walked at a till, and no pay-later provider's connector has been certified yet.

## Tell the customer
A pay-later provider is connected once a partner builds its connector and it passes our certification; it is then a payment method on the retailer's site.
