---
id: erp-netsuite
title: An ERP on NetSuite
area: integrations
topic: erp
asks: Our NetSuite keeps the books: items, prices and customers come from it, and the stores' sales, payments, returns and closings go back
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_netsuite = NetSuite
verified: read 2026-12-13 · the App library's NetSuite card; not run on a site
---
## What you build
Our NetSuite connector, an App library app sold by key. It brings items, prices by price level and customers from NetSuite, and sends each sale as an invoice, each tender as a customer payment, each return as a credit memo, each till close's over or short, cash in and out and store expenses as journal entries, and transfers and counts as inventory moves. You add it to the site with its key.

## Limits
- Ask us which release carries it for the customer before you quote it: each connector is proved against the customer's own system before it goes live.
- The customer's NetSuite account needs SuiteTax: sales wait until the connection's test confirms it, and until the setting says who reports sales to Avalara.
- A sale that sells or cashes out a gift card, carries a surcharge, or is a payment on account is not sent: the customer records it in NetSuite.
- One connection books to one NetSuite subsidiary for one iVendNext company; several connections can share one NetSuite account.
- NetSuite values the stock: iVendNext sends the transfers and counts.
- Expenses, transfers and counts are sent only from the day set for each; left empty, none are sent.

## Tell the customer
Our connector books your stores' sales, payments and returns into NetSuite and takes items, prices and customers from it; gift-card, surcharge and on-account sales you record in NetSuite, and your account needs SuiteTax.
