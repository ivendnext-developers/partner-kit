---
id: own-events-feed
title: A feed of your own app's events
area: integrations
topic: events
asks: Our app gets its own queue of what changed, with business labels
status: ready-with-limits
door: event-feed
blocked-by: -
recipe: recipes/event_feed.md
sample: none
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
The event feed extension point: your app pulls its own queue (sales, customers, stock) and marks each item done.

## Limits
- The kit's client has read this feed on a test site; a restart after a crash has not been run against it: not run.
- An offline sale reaches the queue when the till reconnects, which can be hours later; a change may arrive twice.

## Tell the customer
Your app reads its own queue of changes and nothing is lost while it is down.
