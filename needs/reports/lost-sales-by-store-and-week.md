---
id: lost-sales-by-store-and-week
title: Lost sales by store and week, beside the stock
area: reports
topic: reports-and-bi
asks: Which items customers asked for and left without because the shelf was empty, store by store and week by week, beside what each store has on hand and on order
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/lost_sales.md
sample: samples/s74_lost_sales
request: -
related: lost-sale-when-out-of-stock, run-a-shop-report
verified: 2026-12-16 · laptop (62 tests, 78 of 78 canaries RED) · our test bench, v16 :8110, run pp-20261215T222902Z-2785, 21 of 21 (two stores over two weeks: the lines equal the database's own count by store, week and item and Bin; a quote and two returns not counted; a press stopped at one store and the pass finished it; a store manager saw only their store's lines; a Done run refused in words; every POS day closed) · the App library copy's rehearsal pp-20261215T223022Z-5347, every step 0
---
## What you build
A run as your manifest's own record type: From and To, and the stores (all may be blank: the last four whole weeks, every store). A Desk button on the run calls your service, which counts the till's *Not today* taps as your app's user, on the stores' submitted sales in Sale or Order mode that are not returns and on their POS days, with one grouped read per store, and writes one record per store, week and item, each once (the latest run's count): times asked, of which with no sale open, on hand now, on order, requested and *None here*. It works store after store while the press lasts and a pass every 15 minutes carries on. Each line is its own record, so a store manager limited to their store sees only that store's lines. A Report Builder report lists them.

## Limits
- A count is taps, not units: the till keeps no quantity on a tap.
- Stock is today's, not the week's.
- A quote converted in several passes puts its taps on each sale made from it.
- A site whose POS days have no lost-sale table counts the taps on sales only, and the run says so.

## Tell the customer
Every item your customers asked for and left without, store by store and week by week, each once with the latest count, with what each store has on hand and on order today, worked out whenever a buyer presses the button.
