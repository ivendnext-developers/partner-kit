---
id: erp-netsuite
title: An ERP on NetSuite
area: integrations
topic: erp
asks: Our NetSuite keeps the books: items, prices and customers come from it, and the stores' sales, payments, returns and closings go back
status: not-yet
door: request
blocked-by: product-work
recipe: guide/10_integrations.md
sample: none
request: -
verified: read 2026-12-18 · the help site's *Which systems connect today* (*Coming soon*, page checked 13 Dec, unchanged at 18 Dec) and the App library's NetSuite card; not run on a site
---
## What you build
Nothing yet: our NetSuite connector is *Coming soon* on the help site's *Which systems connect today*, with no date, and cannot be added to a site until that page marks it *Available*. As built today, it brings items, prices by price level and customers from NetSuite, and sends each sale as an invoice, each tender as a customer payment, each return as a credit memo, each till close's over or short, cash in and out and store expenses as journal entries, and transfers and counts as inventory moves.

## Limits
- **Ask us:** whether it will be released in time for the customer's go-live; what it does can still change before its release.
- As built today: the customer's NetSuite account needs SuiteTax: sales wait until the connection's test confirms it.
- As built today: a sale that sells or cashes out a gift card, carries a surcharge, or is a payment on account is not sent: the customer records it in NetSuite.
- As built today: one connection books to one NetSuite subsidiary for one iVendNext company; several connections can share one NetSuite account.
- As built today: NetSuite values the stock: iVendNext sends the transfers and counts.
- As built today: expenses, transfers and counts are sent only from the day set for each; left empty, none are sent.

## Tell the customer
Our NetSuite connector is coming, with no date yet; until then a partner connects NetSuite with an outside app (the card *erp-in-step-both-ways*).
