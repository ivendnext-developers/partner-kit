---
id: business-customer-orders-by-email-or-portal
title: A business customer's orders taken from e-mail or a web page
area: integrations
topic: online-shops-and-orders
asks: A business customer's quotes and orders taken from e-mail or a web page, checked against its credit
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/connected_app.md
sample: none
request: -
related: own-order-or-warehouse-system
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
An outside app reads the customer's e-mails or web page and writes each order as a Sales Order over the API (the card *own-order-or-warehouse-system*); the store picks and delivers it.

## Limits
- Prices come from the business customer's own price list.
- The credit check runs when the order is submitted: not run.
- Reading the e-mail or serving the web page is the outside app's own.

## Tell the customer
Orders a business customer sends by e-mail or from a web page become orders in iVendNext at its own prices.
