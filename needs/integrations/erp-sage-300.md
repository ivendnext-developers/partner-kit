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
verified: read 2026-12-13 · the App library's Sage 300 card; not run on a site
---
## What you build
Our Sage 300 connector, an App library app sold by key. It brings items, units, price lists, kits, customers with credit limits, vendors, tax rates and open purchase orders from Sage 300. It sends each sale, return and payment with the till's prices and tax (or one sale per till close), store orders and deposits, the till's over or short, petty cash, and what a store receives, returns, transfers, counts and writes off. Each night it compares each item's stock with Sage 300 and lists any difference.

## Limits
- Ask us which release carries it for the customer before you quote it: each connector is proved against the customer's own system before it goes live.
- Sage 300 needs its web screens installed and its web API published over HTTPS, with a user for the connector that is not the administrator; nothing is installed on the Sage 300 server.
- One connection serves one Sage 300 company, kept in the same currency as its iVendNext company.
- Nothing before the day iVendNext takes over is sent.
- The nightly stock comparison lists a difference for a person; it fixes nothing.

## Tell the customer
Our connector takes items, prices and customers from your Sage 300 and books your stores' sales, orders and stock moves into it, once each.
