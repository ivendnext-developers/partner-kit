---
id: month-and-season-against-target
title: Each store's month and season against its targets
area: reports
topic: reports-and-bi
asks: See for each store, and for the company, the sales so far this month or season, the share of the target reached and what is still to sell
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/daily_flash.md
sample: samples/s68_daily_flash
request: -
verified: 2026-12-24 · laptop (126 tests, 118 of 118 canaries RED) · our test bench (a month the app made and a season a person made, each store's figures by hand, a store with no target among them)
---
## What you build
Your service adds up the store lines of the daily flashes against the day targets the retailer imported. It makes each month's record by itself. A season is a record a person makes, with a name and two dates.

## Limits
- The figures are the daily flashes' own, approved or not yet, up to yesterday: a day with no flash is counted and said.
- The share reads the days that had a target. A flash keeps the target it was worked out with, so the targets are loaded before the month starts.

## Tell the customer
Any day of the month you see how far each store is from its target, and what it still has to sell.
