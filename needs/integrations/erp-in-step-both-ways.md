---
id: erp-in-step-both-ways
title: The customer's own ERP kept in step both ways
area: integrations
topic: erp
asks: Our ERP and iVendNext kept in step: items, prices, stock and purchase orders
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/system_sync.md
sample: samples/s7_system_sync
request: -
verified: read 2026-12-18 · the recipe and S7 at the kit's main, and release 26.12.0 (the event feed; webhooks still try three times in iVendFramework 16.56.0); not run on a site
popular: yes
---
## What you build
Your outside app on the API and the event feed, keeping its own map of record ids, its own place in the feed, and a nightly reconciliation.

## Limits
- The feed reports a change after it is saved, so your app corrects after the fact.
- Webhooks try three times, then stop: use the feed for anything you must not miss.
- One ERP per company.

## Tell the customer
The ERP and iVendNext stay in step within minutes, and a nightly pass reconciles them.
