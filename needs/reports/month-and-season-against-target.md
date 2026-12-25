---
id: month-and-season-against-target
title: Each store's week, month and season against its targets
area: reports
topic: reports-and-bi
asks: See for each store, and for the company, how far behind or ahead of target this week, month or season is, in money and worst first, against last year too, where it ends at this rate, which stores are getting worse week by week, and what was said about a store last week beside how it stands now
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/daily_flash.md
sample: samples/s68_daily_flash
request: -
verified: 2026-12-25 · laptop (187 tests, 184 of 184 canaries RED) · our test bench (each store's share in the last two whole weeks, on every week, month and season of two companies, equal to a count from the invoices, with a store that had no target for one of them and one shut for three days; a note marked done and read the day after) · 2026-12-25 · laptop (172 tests, 168 of 168 canaries RED) · our test bench (notes by four planners on a month, a week, a season and a finished month: the figure then and now equal to a count from the invoices; a person kept to one store reads that store's notes alone, on the print too; the weeks deleted and made again) · 2026-12-25 · laptop (157 tests, 155 of 155 canaries RED) · our test bench (eight weeks of twelve stores, a week over two months and one over the year's end, weeks from Sunday and from Monday, a store with no target for three of the days, a second company in its own currency, every line equal to a count from the invoices) · 2026-12-25 · laptop (144 tests, 136 of 136 canaries RED) · our test bench (twelve stores over two months and a season, a store shut three days, one with no target, a second company in its own currency, every line equal to a count from the invoices; the reader exports and is refused a change; finance imports a month of targets) · 2026-12-24 · laptop (126 tests, 118 of 118 canaries RED) · our test bench (a month the app made and a season a person made, each store's figures by hand, a store with no target among them)
---
## What you build
Your service adds up the store lines of the daily flashes against the day targets the retailer imported, and writes the store furthest behind first, with its area. It makes each week's and each month's record by itself, a week from the day the site's own settings start one. Each line of a month or a season also says the store's share in the last two whole weeks. One report lists a store's weeks in a row. A planner's note against a store keeps the figure it was written against, beside today's, and prints under the store's line. A season is a record a person makes, with a name and two dates. The record prints, on one page for a chain of about 30 stores before its notes, and a report lists every store to sort and export.

## Limits
- *At this rate* is the whole target times the share so far: arithmetic, not a forecast.
- *Same stores* counts a store on each day it sold both this year and last, so a day it was shut counts on neither side.
- The figures are the daily flashes' own, approved or not yet, up to yesterday: a day with no flash is counted and said.
- The share reads the days that had a target. A flash keeps the target it was worked out with, so the targets are loaded before the month starts.

## Tell the customer
Any day of the month you see which stores are behind their target, by how much, whether a store is getting worse week by week, and where the month ends at this rate. You write what you will do about a store beside it, and a week later you see what you said, how far behind it was then and how far it is now.
