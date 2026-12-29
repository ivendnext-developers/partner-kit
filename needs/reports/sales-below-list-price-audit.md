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
verified: 2026-12-29 · bench (sample S3 1.3.0: markdowns, prices typed at the till, orders and back-office invoices, each recorded once at the percentage worked out by hand)
---
## What you build
Your own service reads each booked sale from the event feed and records every line charged below its price-list rate by more than the retailer's threshold. A store manager reads the findings in Desk, largest first, in a list and a report; filter by date for one month. Start from sample S3.

## Limits
- It judges a sale after it is booked, so it audits and never stops a sale; to stop one, use the card *minimum-selling-price-approval*.
- A line is compared with its own list price, and a price typed at the till with the list price it replaced: a discount on the whole sale, and an item with no list price, are not checked.
- A price changed on the Desk POS screen is not recorded: that screen keeps no list price beside it.
- A till order is checked once, when it is placed; its hand-over or invoice is recorded again only if the price changed.
- The threshold is the retailer's own setting, one record a System Manager makes; it is 10 per cent until then.

## Tell the customer
Every line sold below list by more than your threshold is recorded and shown to your managers in Desk, after the sale; the till is not slowed or stopped.
