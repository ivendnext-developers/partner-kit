---
id: erp-sap-business-one
title: An ERP on SAP Business One
area: integrations
topic: erp
asks: Our SAP Business One receives sales, returns and stock transfers, and keeps customers, products, warehouses and price lists in step
status: not-yet
door: request
blocked-by: product-work
recipe: guide/10_integrations.md
sample: none
request: -
related: erp-in-step-both-ways, finance-stays-in-your-erp
verified: read 2026-12-22 · the help site's *Which systems connect today* (*Coming soon*, page checked 19 Dec) and the App library's SAP Business One card (*Coming soon*); not run on a site
---
## What you build
Nothing yet: our SAP Business One connector is *Coming soon* on the help site's *Which systems connect today*, with no date, and cannot be added to a site until that page marks it *Available*. As built today, it keeps customers, suppliers, products, price lists and warehouses in step between iVendNext and SAP Business One, and posts the stores' sales, returns and stock transfers to it; every sync shows in the connector's monitor, where a failed one is kept and can be retried.

## Limits
- **Ask us:** whether it will be released in time for the customer's go-live; what it does can still change before its release.
- As built today: it is set up on a fresh site, because the first load takes master data from SAP Business One before the customer's own customers, items and warehouses.
- As built today: a store's warehouse needs a cash customer whose name is 15 characters or fewer (SAP Business One limits that code).
- As built today: the customer's SAP administrator installs our add-on in SAP, makes the SAP user for it and opens five stock tables to queries in the Service Layer.
- As built today: one ERP per company, and nobody posts stock in SAP Business One while the opening stock loads.
- As built today: while the connection is on, a till close or store expense it has sent cannot be cancelled in iVendNext.

## Tell the customer
Our SAP Business One connector is coming, with no date yet; until then a partner can build the link between your stores and SAP Business One.
