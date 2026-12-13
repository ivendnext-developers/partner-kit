---
id: erp-sage-x3
title: An ERP on Sage X3 that keeps the master data
area: integrations
topic: erp
asks: Our Sage X3 keeps items, prices, customers and suppliers, and iVendNext takes them as they change
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_sage_x3 = Sage X3
verified: read 2026-12-13 · the App library's Sage X3 card; not run on a site
---
## What you build
Our Sage X3 connector, an App library app sold by key. It brings items, units, product groups, prices, customers with their addresses and groups, suppliers, sites as warehouses, currencies, exchange rates and payment methods from Sage X3, checking on a timer and applying only what changed. With outbound customer sync on, customers made in iVendNext go to Sage X3 under the customer's own code prefix.

## Limits
- Ask us which release carries it for the customer before you quote it: each connector is proved against the customer's own system before it goes live.
- Master data and customers only: the stores' sales, payments and stock stay in iVendNext. Booking them into Sage X3 is an outside app (the card *erp-in-step-both-ways*), or ask us.
- Where Sage X3 prices by quantity, the price for the smallest quantity is the price.
- We set up our own read views on the customer's Sage X3 before the first load.
- One connection serves one Sage X3 folder and company code.
- A record that cannot apply yet waits and says what it needs.

## Tell the customer
Our connector keeps iVendNext's items, prices, customers and suppliers in step with your Sage X3; your stores' sales stay in iVendNext and are not booked into Sage X3 by it.
