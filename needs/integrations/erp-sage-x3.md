---
id: erp-sage-x3
title: An ERP on Sage X3 that keeps the master data
area: integrations
topic: erp
asks: Our Sage X3 keeps items, prices, customers and suppliers, and iVendNext takes them as they change
status: not-yet
door: request
blocked-by: product-work
recipe: guide/10_integrations.md
sample: none
request: -
verified: read 2026-12-18 · the help site's *Which systems connect today* (*Coming soon*, page checked 13 Dec, unchanged at 18 Dec) and the App library's Sage X3 card; not run on a site
---
## What you build
Nothing yet: our Sage X3 connector is *Coming soon* on the help site's *Which systems connect today*, with no date, and cannot be added to a site until that page marks it *Available*. As built today, it brings items, units, product groups, prices, customers with their addresses and groups, suppliers, sites as warehouses, currencies, exchange rates and payment methods from Sage X3, checking on a timer and applying only what changed. With outbound customer sync on, customers made in iVendNext go to Sage X3 under the customer's own code prefix.

## Limits
- **Ask us:** whether it will be released in time for the customer's go-live; what it does can still change before its release.
- As built today: master data and customers only: the stores' sales, payments and stock stay in iVendNext. Booking them into Sage X3 is an outside app (the card *erp-in-step-both-ways*), or ask us.
- As built today: where Sage X3 prices by quantity, the price for the smallest quantity is the price.
- As built today: we set up our own read views on the customer's Sage X3 before the first load.
- As built today: one connection serves one Sage X3 folder and company code.
- As built today: a record that cannot apply yet waits and says what it needs.

## Tell the customer
Our Sage X3 connector is coming, with no date yet; until then a partner connects Sage X3 with an outside app (the card *erp-in-step-both-ways*).
