---
id: mpesa-at-the-till
title: Customers pay with M-Pesa (Safaricom, Kenya) at the till
area: integrations
topic: payments-and-fiscal
asks: Customers pay with M-Pesa at the till, from a request sent to their phone
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: none
sample: none
request: -
app: ivendnext_pay_mpesa = M-Pesa payments
related: own-payment-connector
verified: read 2026-12-13 · the App library's M-Pesa payments card; not run on a site
---
## What you build
Our M-Pesa app, an App library app sold by key, on the iVendNext payments platform. The till sends a Lipa Na M-Pesa request for the amount due to the customer's phone, and records each request against its sale with M-Pesa's own reference; Pay Bill or Buy Goods.

## Limits
- Safaricom's M-Pesa in Kenya, with the till online.
- M-Pesa takes whole shillings, so an amount due with cents is not sent.
- The request goes to the mobile number saved on the customer.
- A refund is not paid back through the app: pay it from the M-Pesa business account.
- Needs the customer's own Safaricom Daraja app and a Lipa Na M-Pesa shortcode with its passkey.
- Another mobile-money provider is a partner's connector (the card *own-payment-connector*).

## Tell the customer
Customers in Kenya pay with M-Pesa at an online till from a request on their phone, for amounts in whole shillings; refunds are paid from your M-Pesa business account.
