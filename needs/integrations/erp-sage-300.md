---
id: erp-sage-300
title: An ERP on Sage 300
area: integrations
topic: erp
asks: Our Sage 300 keeps the books and masters: items, prices, customers and vendors come from it, and the stores' sales, orders and stock moves go back
status: not-yet
door: request
blocked-by: product-work
recipe: guide/10_integrations.md
sample: none
request: -
verified: read 2026-12-13 · the help site's *Which systems connect today* (*Coming soon*) and the App library's Sage 300 card; not run on a site
---
## What you build
Nothing yet: our Sage 300 connector is *Coming soon* on the help site's *Which systems connect today*, with no date, and cannot be added to a site until that page marks it *Available*. As built today, it brings items, units, price lists, kits, customers with credit limits, vendors, tax rates and open purchase orders from Sage 300. It sends each sale, return and payment with the till's prices and tax (or one sale per till close), store orders and deposits, the till's over or short, petty cash, and what a store receives, returns, transfers, counts and writes off. Each night it compares each item's stock with Sage 300 and lists any difference.

## Limits
- **Ask us:** whether it will be released in time for the customer's go-live; what it does can still change before its release.
- As built today: Sage 300 needs its web screens installed and its web API published over HTTPS, with a user for the connector that is not the administrator; nothing is installed on the Sage 300 server.
- As built today: one connection serves one Sage 300 company, kept in the same currency as its iVendNext company.
- As built today: nothing before the day iVendNext takes over is sent.
- As built today: the nightly stock comparison lists a difference for a person; it fixes nothing.

## Tell the customer
Our Sage 300 connector is coming, with no date yet; until then a partner connects Sage 300 with an outside app (the card *erp-in-step-both-ways*).
