---
id: sales-by-item-server-day-part
title: Sales by item, by who rang them and by the part of the day
area: reports
topic: reports-and-bi
asks: See what sold, who sold it and when in the day (breakfast, lunch, dinner) across stores
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/restaurant_back_office.md
sample: samples/s45_restaurant_back_office
request: -
verified: read 2026-12-18 · the App library's Restaurant back office card (1.2.5) and sample S45's README; not run on a site
related: recipes-off-stock, food-cost-by-recipe
---
## What you build
The App library's Recipes and food cost answers it as listed; S45 is the same app to copy. *Sales by item* names each line's item, amount, till user, the check's server and the day part. *Covers, turns and tips* gives one row per store's day, with its sales, covers, table turns, average time at the table, tips and sales net of tax, and a Totals row. Each check's table, server, covers and tip stay on that day's issue, where tips by server are read.

## Limits
- A sale shows once *Issue ingredients* has taken it up, pressed once a day.
- Covers, turns and servers come from table checks; counter sales show 0.
- Tips by server are listed per check on each issue, not as a report of their own.
- Only till sales; *Sales by item* shows at most 2,500 lines at a time.

## Tell the customer
One report of sales by item, by who rang them and by breakfast, lunch or dinner, across your stores, up to the last day your *Issue ingredients* was pressed.
