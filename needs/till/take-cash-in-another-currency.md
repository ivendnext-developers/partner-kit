---
id: take-cash-in-another-currency
title: Cash taken in another currency, with change in the store's own
area: till
topic: payment
asks: Take dollars or euros at the till and give change in our own currency
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the help site's *What iVendNext offers a travel retail chain* and *Setting up a duty-free store* and the till's code in the December release; not run on a site
---
## What you build
A setting in iVendNext Desk: a cash payment method for each currency the store takes, with over-tender allowed, and a Currency Exchange rate for each currency. The cashier picks the currency, enters what the customer handed over, and the till works out the change in the store's currency. At the close each currency is counted on its own.

## Limits
- With no exchange rate, the till refuses that currency.
- Only a till with a cash drawer takes cash.
- Change is given in the store's own currency.
- Offline: not run.
- Not run on a site.

## Tell the customer
Customers pay cash in the currencies you take, and get their change in your own.
