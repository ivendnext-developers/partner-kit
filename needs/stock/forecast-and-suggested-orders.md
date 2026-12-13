---
id: forecast-and-suggested-orders
title: Forecasts of stock, sales and cash, with purchase orders drafted for review
area: stock
topic: alerts-and-reorder
asks: Forecast what we will sell and what to reorder, and draft the purchase orders for us to check
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
app: ivendnext_foresight = Foresight
related: low-stock-reminder
verified: read 2026-12-13 · the App library's Foresight card; not run on a site
---
## What you build
Our Foresight app, an App library app sold by key. It predicts use per warehouse and drafts a purchase order when stock runs low, predicts what each customer will buy next and who may leave, and projects cash flow with alerts, from the customer's own iVendNext data.

## Limits
- Suggested orders are drafts for the team to review; keep automatic orders off, or draft only, for the first two weeks.
- The items to forecast must be flagged, each with its lead time and default supplier.
- The cash thresholds are set per business and have no default.
- It uses no outside system.

## Tell the customer
iVendNext forecasts your stock, sales and cash from your own data and drafts the purchase orders for your buyers to check.
