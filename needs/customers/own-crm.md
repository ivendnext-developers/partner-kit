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
verified: carried 2026-10-15 · not re-run; the campaigns line added 2026-12-13, not run
---
## What you build
Your outside app reads customers and sales over the API and the feed and writes them to the CRM.

## Limits
- Read the event feed scoped to your app (the card *own-events-feed*); the kit's older samples read the shared feed, whose key is not limited to one app.
- The feed reports a change after it is saved, so your app corrects after the fact.
- A marketing platform's campaigns can read each customer's consent before every send (the card *customer-consent*); segments and journeys are the platform's own.

## Tell the customer
The CRM receives customers and sales shortly after they are saved.
