---
id: customer-segments
title: Lists of customers by last visit, visits and spend, kept up to date
area: customers
topic: history-and-crm
asks: Our marketing team builds lists of customers (regulars who stopped coming, big spenders at a store, a group's members who gave consent), sees how many fit before using a list, and the list stays up to date by itself
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/customer_segments.md
sample: samples/s79_customer_segments
request: -
related: own-crm, customer-consent
verified: 2026-12-16 · laptop (46 tests, every canary RED) · our test bench, v16 (till sales to five customers at two stores over a year: each customer's visits and net spend equal the database's own sums; Count through the site's own Desk action; four segments' members by last visit, visits, home store and consent; a paused list kept, a draft emptied, an erased customer gone from every list, a new phone followed)
---
## What you build
One activity record per named customer, your manifest's own, worked out each night from the till's sales (last visit, visits and net spend in 90 and 365 days, home store, customer group); a segment record that is a rule over it from a closed list of conditions, sized by a **Count** press; and, while the segment is *Active* in its workflow, one member record per customer who fits, with the phone and e-mail the site fetches.

## Limits
- Only the till's sales are read: a customer who never bought at a till is in no segment.
- The app sends nothing and changes no customer group or price: a sender reads the members and asks Consent before each send.
- A retailer with a marketing platform builds its segments there instead (the card *own-crm*).

## Tell the customer
Your marketing team picks customers by when they last came in, how often and how much they spend, and only those who gave consent when a list asks for it.
