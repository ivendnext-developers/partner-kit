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
verified: read 2026-12-13 · the App library's WooCommerce card and the help site's *What syncs today* and *Limits to expect*; not run on a site
---
## What you build
Our WooCommerce connector, an App library app sold by key: products, prices, tax rates and stock (every five minutes, less a buffer per warehouse) out to the web store; customers, paid orders, payments and refunds in, as a Sales Order or a Sales Invoice. Shoppers can collect a web order from a store and pay with their loyalty points. You add it to the site with its key.

## Limits
- It does not reserve stock at checkout: the web store shows one figure for the chosen warehouses, and a buffer narrows, never removes, the chance of selling the last unit twice.
- Of the till's vouchers, only a percentage voucher for one named product, issued to a customer with an e-mail address, works online; one voucher can be spent in both places within a few minutes.
- A gift card cannot be spent online.
- Pictures and descriptions are sent once, when the product is created on the web store.
- A subscription or auto-replenish plug-in is the web store's own, and the kit has no route for a subscription. Each order the plug-in places is a web order; a renewal order it makes on its own is not run.

## Tell the customer
Our connector keeps the WooCommerce store in step with your stores' catalogue, prices, stock and orders; it does not hold stock for a web order, and of the till's vouchers only a percentage voucher for one named product works online.
