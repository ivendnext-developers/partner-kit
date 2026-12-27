---
id: nightly-job
title: Something done every night
area: reports
topic: scheduled-jobs
asks: Open quotations cancelled every night; a report sent every morning
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/connected_app.md
sample: none
request: -
verified: read 2026-12-18 · the recipe at the kit's main (an outside app on a schedule over the record API, unchanged in 26.12.0); not run on a site
---
## What you build
An outside app on a schedule, over the record API. To mail a report every morning no app is needed: the card *report-mailed-on-a-schedule*.

## Limits
- It runs at the time you choose, not at the moment the till closes.

## Tell the customer
The job runs every night at the agreed time.
