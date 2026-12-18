---
id: head-office-bi
title: Head-office reports and BI
area: reports
topic: reports-and-bi
asks: Head-office reports and our BI tool fed with sales and stock
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/bi_feed.md
sample: samples/s9_bi_feed
request: -
verified: read 2026-12-18 · the recipe and S9, which reads a day close's sales in both the version 16 and version 15 shapes (kit #466, release 26.12.0); not run on a site
---
## What you build
An outside app on the feed and bulk reads fills the BI tool.

## Limits
- Rows are as of extraction: a later change to a booked sale, other than a return or a cancellation, is not followed.
- Offline sales arrive late, when the till syncs.
- How busy each store's tills are, live: tills open and sales per hour from the feed; queue length needs the store's own sensors.

## Tell the customer
Head office sees sales and stock in its own BI tool, shortly after they are booked.
