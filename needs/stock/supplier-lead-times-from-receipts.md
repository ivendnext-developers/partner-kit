---
id: supplier-lead-times-from-receipts
title: How long each supplier really takes, and lead times put right
area: stock
topic: moves-and-orders
asks: Show how long each supplier really takes to deliver, how many orders come late or short, and put the lead times on the items right from the orders and receipts themselves
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/supplier_lead_times.md
sample: samples/s99_supplier_lead_times
request: -
related: supplier-delivery-scorecard, forecast-and-suggested-orders, low-stock-reminder
verified: 2026-12-28 · laptop · our test bench, v16
---
## What you build
A service that reads the last 90 days of purchase orders and receipts each night. It keeps one record a supplier (how long its orders took, how many came late or short, its last deliveries) and one for each item whose *Lead Time in days* the deliveries say is wrong. A buyer saves the proposed lead times at one press, on a supplier's items or on the ones they tick, or keeps their own figure.

## Limits
- An item has one lead time for every store.
- It counts goods received against a purchase order. Goods booked in on the supplier's invoice count for *Short* only, because nothing says when they came.
- A receipt booked days late makes a supplier look slower.
- It takes three orders to call a lead time too short, and six to call it too long.
- It changes no reorder level. From release 27.1.0 *Reorder Levels by Store* proposes the levels from the new lead times.

## Tell the customer
You see how long each supplier really takes, and correct the lead time on its items at one press. New orders then ask for their goods by the right day.
