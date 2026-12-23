---
id: customer-capture-rate
title: How many sales each store and cashier leave on the cash customer
area: reports
topic: reports-and-bi
asks: See, by store and by cashier, how many till sales named a customer and how many were left on the store's cash customer, so stores can be coached to name the customer
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/daily_flash.md
sample: samples/s68_daily_flash
request: -
verified: 2026-12-15 · laptop (71 tests, 68 of 68 canaries RED) · our test bench (sales named and left on the cash customer by two cashiers, the share by store and cashier on the day's flash, an update from the listed version keeping its service on)
---
## What you build
Your service reads the day's till sales one by one (the till, who rang it, its customer and its time) and counts, for each store and cashier, the sales whose customer is not the till's default customer or the store's cash customer. It writes the counts and the share on the day's flash record: the customer names stay in iVendNext.

## Limits
- A refund is not counted: it carries the customer of the sale it refunds. Nor is an order or its hand-over: an order always names a customer.
- The share is per day; a week is the day's flashes side by side in the report *Daily flashes*.
- Another store's cash customer counts as a named customer, as the till itself treats it.

## Tell the customer
Each morning you see which stores and cashiers name the customer on a sale and which leave it on the cash customer, so loyalty and marketing reach more of the people who buy.
