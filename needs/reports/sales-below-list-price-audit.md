---
id: sales-below-list-price-audit
title: Every line sold below list price, listed for the manager
area: reports
topic: reports-and-bi
asks: A list of every sale line charged below its list price by more than a set share, to audit discounts and price overrides
status: ready-with-limits
door: event-feed
blocked-by: -
recipe: recipes/event_feed.md
sample: samples/s3_price_audit
request: -
verified: read 2026-12-27 · sample S3's README (version 1.2.0, *Below list price* in the App library), its service and its manifest; not run again
---
## What you build
Your own service reads each booked sale from the event feed and records every line charged below its price-list rate by more than the retailer's threshold. A store manager reads the findings in Desk, largest first, in a list and a report; filter by date for one month. Start from sample S3.

## Limits
- It judges a sale after it is booked, so it audits and never stops a sale; to stop one, use the card *minimum-selling-price-approval*.
- A line is compared with its own list price: a discount on the whole sale, and an item with no list price, are not checked.
- A till order is checked once, when it is placed; its hand-over or invoice is recorded again only if the price changed.
- The threshold is the retailer's own setting, one record a System Manager makes; it is 10 per cent until then.

## Tell the customer
Every line sold below list by more than your threshold is recorded and shown to your managers in Desk, after the sale; the till is not slowed or stopped.
