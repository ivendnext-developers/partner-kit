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
verified: 2026-12-28 · laptop (65 tests, 34 of 34 canaries RED) · our test bench, on the code of release 27.1.0 (23 offers, each beside what the till gives; the price to the cent beside the till's, a walk-in customer with a price list of their own included)
---
## What you build
Our Price-checker kiosk app, from the App library (free): a tablet on the floor where a shopper scans an item and sees its name, picture and price and, from release 27.1.0, the offer on it. To build your own, it is a page your app serves on a screen in the store, reading items and prices over the API (the recipe).

## Limits
- On a site at release 26.12.0 the kiosk shows no price: it says *This store is not set up for price checks*. It prices from the next update of 26.12 or release 27.1.0, with no change to the app, so set it up then.
- It shows the price of one unit before any offer; promotions are worked out at the till.
- From release 27.1.0 it names one offer on the item, in the promotion's *Description*: the first the store's tills try. It does not name an offer on the whole sale, on every item, on another unit, on a parent item group, on some lots, or on goods sold by weight.
- It reads only, needs no sign-in on the tablet, and shows nothing a shopper could not see.
- It needs a connection (not run).

## Tell the customer
Shoppers scan an item at the checker and see its name, picture and price, and from release 27.1.0 the offer on it; on a site at release 26.12.0, from its next update.
