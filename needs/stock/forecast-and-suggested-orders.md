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
verified: read 2026-12-13 · the App library's Foresight card, the help site's *What iVendNext offers a distributor* and the Item Reorder record in the December release; not run on a site
---
## What you build
Our Foresight app, an App library app sold by key. It predicts use per warehouse and drafts a purchase order when stock runs low, predicts what each customer will buy next and who may leave, and projects cash flow with alerts, from the customer's own iVendNext data.

Where the customer reorders to a fixed par level instead of a forecast, no app is needed: a reorder level and quantity per store on the item raises a request once a day (the card *low-stock-reminder*).

## Limits
- Suggested orders are drafts for the team to review; keep automatic orders off, or draft only, for the first two weeks.
- The items to forecast must be flagged, each with its lead time and default supplier.
- The cash thresholds are set per business and have no default.
- It uses no outside system.
- The par-level request is submitted, not a draft, and is a material request, not a purchase order.

## Tell the customer
iVendNext forecasts your stock, sales and cash from your own data and drafts the purchase orders for your buyers to check; fixed par levels per store raise a reorder request once a day without the app.
