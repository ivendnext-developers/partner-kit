---
id: visitors-who-bought
title: How many of a store's visitors bought
area: reports
topic: reports-and-bi
asks: Put the door counter's visitors beside the till's sales, by store, day and hour, and over the last seven days, so a store manager sees whether fewer people came or fewer of them bought
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/daily_flash.md
sample: samples/s68_daily_flash
request: -
verified: 2026-12-24 · laptop (126 tests, 118 of 118 canaries RED) · our test bench (a door counter's own user writing a day and changing it, who bought beside 14 kinds of sale and order by hand, a file loaded with Data Import)
---
## What you build
The door counter's system sends a store's visitors by hour in one call, as a user with one role; or a person loads the counter's file with Data Import. Your service's hourly pass reads the till's sales for that store and day and writes how many bought, the share, and the share over the last seven days.

## Limits
- Each counter maker's own link is yours to build: the app gives one plain call.
- A visitor who bought is a sale, or an order on the day it is placed. A family of four with one sale is one in four.
- An hour with no count is left out, its sales too.

## Tell the customer
Each week your store managers see how many of their visitors bought, by day and hour, so they know whether to bring people in or to serve them better.
