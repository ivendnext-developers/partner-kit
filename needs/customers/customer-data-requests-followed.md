---
id: customer-data-requests-followed
title: A customer's data requests followed to their close
area: customers
topic: customer-records
asks: Log every request to see, correct or erase a customer's data, check who is asking, answer by the legal date and keep proof of what was done
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/consent.md
sample: samples/s69_consent
request: -
verified: run on a bench 2026-12-15
related: personal-data-erased-on-request, customer-consent
---
## What you build
The App library's Consent answers it from version 1.1. Store staff record each request with the date to answer by; a manager checks who is asking, answers or refuses it, and each step asks for what it needs; a report lists the open requests by date. Sample S69 is the same app to copy and change.

## Limits
- The app does not gather the customer's data for a request to see it: the manager collects it in Desk and attaches what was sent.
- An erasure is the till's own *Erase personal data* on the customer (version 16 sites), after the customer's consents and any copy sent for an earlier request are removed; sales and loyalty points are kept, and so is the customer's ID (the name, where customers are named by it).
- The date to answer by is typed on each request: the law you work under decides it. A reminder before the date is a Desk Notification you add (the recipe's settings).
- *Erase personal data* is pressed by someone who may delete a customer (a Sales Master Manager or a System Manager), and refuses while a sale, order or balance is open.

## Tell the customer
Every request about a customer's data is logged with its date to answer by, checked and answered, with proof of what was done.
