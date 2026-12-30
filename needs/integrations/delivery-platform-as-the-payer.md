---
id: delivery-platform-as-the-payer
title: A delivery platform pays for its orders
area: integrations
topic: online-shops-and-orders
asks: Orders from a delivery platform (an aggregator, a food delivery app) are paid by the platform: we see what it owes us and settle each payout against many sales
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: account-customers-and-credit-limits, pay-an-account-at-the-till, insurance-co-payment, payment-methods-for-sale
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); run on a sandbox 2026-12-30: one Payment Entry with a 15% commission as a deduction settled three open invoices of one customer, made in Desk; a payment on an account run at the till on 2026-12-27 (the card pay-an-account-at-the-till)
---
## What you build
Nothing to build. Make the platform a customer with a credit limit, and offer *On Account* at the till: the cashier names the platform as the sale's customer and puts the sale on account. Each such sale posts its own invoice at once, so what the platform owes shows by customer straight away. When a payout comes, one Payment Entry in iVendNext Desk (*Get Outstanding Invoices*) spreads it over the invoices it covers, with the platform's commission as a deduction.

## Limits
- The platform is the sale's customer, so the person who ordered is not on it. Keep the platform's order number in a sale detail (the card *required-sale-details-for-some-customers*).
- On account needs a connection and a credit limit on the customer, and is refused for the store's walk-in customer (the card *account-customers-and-credit-limits*).
- To keep the shopper as the customer and book only the platform's share to the platform, use *Third-party payer* from the App library (the card *insurance-co-payment* shows it).
- The platform's own prices are a price list (the card *derived-price-list*); the one way its customers may pay is a rule (the card *payment-methods-for-sale*).
- Orders do not arrive by themselves: the cashier rings each one, unless an outside app of yours brings them in. Nothing loads the platform's payout file either: a person enters the payment.
- Once the platform reaches its credit limit, further sales on its account are refused.
- The sale put on the platform's account at the till was read, not run.

## Tell the customer
Sales for a delivery platform go on the platform's account at the till; you see what it owes and settle each payout against the sales it covers.
