---
id: customer-segments
title: Lists of customers by last visit, spend, loyalty level and loyalty points about to expire
area: customers
topic: history-and-crm
asks: Our marketing team builds lists of customers (regulars who stopped coming, big spenders at a store, a group's members who gave consent, members about to lose loyalty points), sees how many fit and what they buy before using a list, and the list stays up to date by itself
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/customer_segments.md
sample: samples/s79_customer_segments
request: -
related: own-crm, customer-consent
verified: 2026-12-25 · laptop (102 tests, every canary RED) · our test bench, v16 (each customer's visits and net spend by hand; lists by last visit, consent, loyalty member, level and loyalty points expiring on day 30, not day 31; a level renamed; what a list buys to the cent over two stores, with a return, an order handed over later, one changed and one canceled; a person kept to one store sees that store's answer alone)
---
## What you build
One activity record per named customer, your manifest's own, worked out each night from the till's sales (last visit, visits and net spend in 90 and 365 days, home store, customer group) and, for loyalty members, the level and the day their next loyalty points expire; a segment record that is a rule over it from a closed list of conditions, sized by a **Count** press; what those customers buy, by item group, on a second press; and, while the segment is *Active* in its workflow, one member record per customer who fits, with the phone and e-mail the site fetches.

## Limits
- Only the till's sales are read: a customer who never bought at a till is in no segment, but for loyalty members on a list with a loyalty condition.
- The app sends nothing and changes no customer group or price: a sender reads the members and asks Consent before each send.
- A retailer with a marketing platform builds its segments there instead (the card *own-crm*).

## Tell the customer
Your marketing team picks customers by when they last came in, how often and how much they spend, their loyalty level and the loyalty points they are about to lose, sees what each list buys, and writes only to those who gave consent when a list asks for it.
