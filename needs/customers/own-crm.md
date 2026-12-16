---
id: own-crm
title: The customer's own CRM kept up to date
area: customers
topic: history-and-crm
asks: Our CRM sees our customers and their sales
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/connected_app.md
sample: none
request: -
related: own-events-feed, customer-consent, customer-segments
verified: read 2026-12-13 · the till app's event feed in the December release and the kit's event feed recipe; not run on a site
---
## What you build
Your outside app reads customers and sales over the record API and its own event feed (*customer.created*, *customer.updated*, *sale.booked*, *return.booked*) and writes them to the CRM.

## Limits
- Read the event feed scoped to your app (the card *own-events-feed*); the kit's system-sync sample still reads the shared feed, whose key is not limited to one app.
- The feed reports a change after it is saved, at least once: your app corrects after the fact and ignores a repeat. A sale rung offline arrives when the till syncs.
- If you follow both till sales and invoices, skip the day's roll-up invoice, or every sale counts twice.
- A marketing platform's campaigns can read each customer's consent before every send (the card *customer-consent*); segments and journeys are the platform's own. A retailer with no platform keeps lists of its customers with the card *customer-segments*.

## Tell the customer
The CRM receives new and changed customers, and each sale and return, shortly after they are saved in iVendNext.
