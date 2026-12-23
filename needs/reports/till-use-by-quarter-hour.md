---
id: till-use-by-quarter-hour
title: How busy each store's tills were, by quarter hour
area: reports
topic: reports-and-bi
asks: A board of the sales rung in each quarter of each hour, by store, with how many tills were used, to plan how many checkouts to staff
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/daily_flash.md
sample: samples/s68_daily_flash
request: -
verified: 2026-12-15 · laptop (71 tests, 68 of 68 canaries RED) · our test bench (sales at known times on two tills, counted in their quarter hours with the tills used, an update from the listed version keeping its service on)
---
## What you build
Your service reads each till sale's time and till for the day and writes one row a store and hour on the day's flash record: the sales and refunds rung in each quarter of the hour and how many of the store's tills rang them. Hours with no sale are left out.

## Limits
- It is yesterday's board, ready each morning, not a live screen; for today so far, make today's flash and press **Work out again**.
- Orders taken and handed over are not counted: only sales and refunds are.
- Queue length and waiting time need sensors at the checkout: this counts what the tills rang.
- A store's hours follow its own time zone when the store has one; a till is each POS Terminal the sales name.
- The time is when the sale was saved; a sale the till kept while offline counts at the time it reached iVendNext.

## Tell the customer
Every morning each store sees when its tills were busiest, quarter hour by quarter hour, and how many tills were open for it, so the rota puts people on the checkouts when the customers come.
