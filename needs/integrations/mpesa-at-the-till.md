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
verified: read 2026-12-18 · the App library's M-Pesa payments card, the help site's *M-Pesa* page (*Taking M-Pesa at the till*), and the till's changelog (the phone request comes with train T76, after 26.12.0's tag); not run on a site
---
## What you build
Our M-Pesa app, an App library app sold by key, on the iVendNext payments platform. The till sends a Lipa Na M-Pesa request for the amount due to the customer's phone, and records each request against its sale with M-Pesa's own reference; Pay Bill or Buy Goods.

## Limits
- On 26.12.0 the cashier takes M-Pesa with a payment method of type *Custom*: the customer pays your shortcode and the cashier types M-Pesa's confirmation code, kept on the sale's payment (the help site's *M-Pesa*); this needs no app. The request sent to the customer's phone, by our app, comes with release 27.1.0.
- Safaricom's M-Pesa in Kenya, with the till online.
- M-Pesa takes whole shillings, so an amount due with cents is not sent.
- The request goes to the mobile number saved on the customer.
- A refund is not paid back through the app: pay it from the M-Pesa business account.
- Needs the customer's own Safaricom Daraja app and a Lipa Na M-Pesa shortcode with its passkey.
- Another mobile-money provider is a partner's connector (the card *own-payment-connector*).

## Tell the customer
Customers in Kenya pay with M-Pesa at the till today, and the cashier types M-Pesa's confirmation code; from release 27.1.0 the till sends the request to the customer's phone, for amounts in whole shillings. Refunds are paid from your M-Pesa business account.
