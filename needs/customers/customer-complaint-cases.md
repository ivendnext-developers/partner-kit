---
id: customer-complaint-cases
title: Customer complaints kept as cases with an owner and a due date
area: customers
topic: history-and-crm
asks: Customer complaints and feedback kept as cases with an owner, a target date and escalation
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/manifest.md
sample: none
request: -
related: own-records-in-desk
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
A record type of your own for a case, with its customer, owner, target date and status, declared in your manifest and assigned in iVendNext Desk (the card *own-records-in-desk*).

## Limits
- The engine's own case record stays hidden on retail sites: the case is your record.
- Escalation is a Notification on the target date: not run.
- Feedback asked after a sale is the card *post-sale-feedback*.

## Tell the customer
Complaints are kept as cases with an owner and a due date in iVendNext Desk, and a reminder can be set for the date.
