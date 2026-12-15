---
id: orders-to-the-store-with-the-stock
title: An order sent to the store that holds its stock
area: integrations
topic: online-shops-and-orders
asks: An order taken by phone or entered in Desk should ship from the store that has every item in stock, not always from the customer's own store
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/call_centre_orders.md
sample: samples/s35_call_centre_orders
request: -
verified: run on a bench 2026-12-15
related: call-centre-orders-by-district
---
## What you build
The App library's Call-centre orders by district answers it from version 1.1. The retailer sets *Ship from* to *The nearest store with the stock* once, on the top of its Territory tree. *Send to store* on a draft sales order then keeps the district's own Serving store when it holds every line, and otherwise writes the nearest Serving store that does, on the order and every line. Sample S35 is the same app to copy and change.

## Limits
- An agent presses the button on a draft. An order a web-shop or marketplace connector brings in is submitted with the warehouse the connector's settings name, so it is not routed by this app.
- Stock is read when the button is pressed (less what submitted orders reserve and what the tills sold that the day's close has not booked yet): the draft holds nothing until it is submitted.
- Near is the retailer's district tree, not the road distance.
- If no store holds every line, the order stays at its own store and the agent is told; it is never split between stores.
- The new store's own tax or prices can change the total; the agent is told the new total.

## Tell the customer
Your agent presses one button and the order ships from the nearest store that has everything in stock.
