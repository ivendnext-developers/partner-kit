---
id: online-shop-woocommerce
title: A web store on WooCommerce
area: integrations
topic: online-shops-and-orders
asks: Our WooCommerce web store linked to the stores, with its subscription orders
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_woocommerce = WooCommerce
verified: carried 2026-10-15 · not re-run; subscription limit added 2026-11-22, not run; what it does read 2026-12-13 from the App library's WooCommerce card
---
## What you build
Our WooCommerce connector, an App library app sold by key: products, prices, tax rates and stock out to the web store; customers, paid orders, payments and refunds in, as a Sales Order or a Sales Invoice. Shoppers can collect a web order from a store. You add it to the site with its key.

## Limits
- It does not reserve stock.
- It takes percentage vouchers only.
- A subscription or auto-replenish plug-in is the web store's own, and the kit has no route for a subscription. Each order the plug-in places is a web order; a renewal order it makes on its own is not run.

## Tell the customer
Our connector links the WooCommerce store; it does not hold stock for an order, and vouchers are percentages.
