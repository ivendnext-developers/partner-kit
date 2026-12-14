---
id: erp-sage-300
title: An ERP on Sage 300
area: integrations
topic: erp
asks: Our Sage 300 keeps the books and masters: items, prices, customers and vendors come from it, and the stores' sales, orders and stock moves go back
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_sage_300 = Sage 300
verified: read 2026-12-14 · the help site's *Which systems connect today* (*Available* since 14 Dec), its Sage 300 page and the App library's Sage 300 card (2.1.0); not run on a site
---
## What you build
Our Sage 300 connector, an App library app sold by key, which you or we add to the site. It brings items, units, categories, price lists and prices, kits, customers with credit limits and delivery addresses, salespersons, tax rates, currencies, locations, vendors and open purchase orders from Sage 300. It sends each sale, return and payment with the till's prices and tax (or one sale per till closing, with *Summarise Sales*), store orders and deposits, quotes, payments on account, the till's over or short, petty cash and customers made at a store, and what a store receives, returns, transfers, counts and writes off; head office's receipts, orders and invoices come back. Its records show on the Integrations Hub.

## Limits
- Ask us which build the customer's site runs before you quote it: each connector is proved against the customer's own system before it goes live.
- Works with Sage 300 2023 with its web screens installed and its web API published over HTTPS, and a user for the connector that is not ADMIN; nothing is installed on the Sage 300 server.
- One connection serves one Sage 300 company, kept in the same currency as its iVendNext company.
- Nothing before the *Start From* day, when iVendNext takes over, is sent.
- The nightly stock comparison lists each item whose total differs from Sage 300, for a person to settle; it fixes nothing.

## Tell the customer
Our connector keeps your Sage 300 as the books and masters: items, prices, customers and vendors come from it, and your stores' sales, payments, orders and stock moves go back to it.
