---
id: price-checker-on-floor
title: A price checker on the shop floor
area: prices
topic: price-lists
asks: A price checker shoppers use on the shop floor
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/price_checker.md
sample: samples/s24_price_checker
request: -
verified: read 2026-12-13 · the App library's Price-checker kiosk card; not run on a site
---
## What you build
Our Price-checker kiosk app, from the App library (free): a tablet on the floor where a shopper scans an item and sees its name, picture and price. To build your own, it is a page your app serves on a screen in the store, reading items and prices over the API (the recipe).

## Limits
- It shows the list price of one unit; promotions are worked out at the till.
- It reads only, needs no sign-in on the tablet, and shows nothing a shopper could not see.
- It needs a connection (not run).

## Tell the customer
Shoppers scan an item at the checker and see its name, picture and price.
