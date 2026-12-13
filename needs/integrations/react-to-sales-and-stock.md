---
id: react-to-sales-and-stock
title: Your system told of sales, returns and stock moves
area: integrations
topic: events
asks: Our system hears about every sale, return and stock move
status: ready-with-limits
door: event-feed
blocked-by: -
recipe: recipes/event_feed.md
sample: none
request: -
related: own-events-feed
verified: read 2026-12-13 · the till app's event feed in the December release and the kit's event feed recipe; not run on a site
---
## What you build
Your outside app reads its own event feed and reacts to each label: *sale.booked*, *return.booked*, *sale.cancelled*, *stock.moved* (transfers and other stock entries), *goods.received* and *stock.counted*. The event feed recipe.

## Limits
- At least once, and several events per sale: act on the label you need, mark every event done, and ignore a repeat.
- A return to a supplier also reads *goods.received*: check whether the receipt is a return.
- A sale rung offline reaches the feed when the till syncs, possibly hours later.
- If you follow both till sales and invoices, skip the day's roll-up invoice, or every sale counts twice.
- Webhooks are tried three times within seconds, then dropped: use the feed for anything you must not miss.

## Tell the customer
Your system hears of each sale, return and stock move shortly after it is saved, and catches up on what it missed while it was down.
