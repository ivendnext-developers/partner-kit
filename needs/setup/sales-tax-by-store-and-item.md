---
id: sales-tax-by-store-and-item
title: Sales tax at each store's own rate, and by item
area: setup
topic: tax
asks: Each store charges its own state's sales tax, exempt items take none, and cheaper clothing can take a lower rate
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: tax-exempt-customer, country-tax-rules
verified: read 2026-12-13 · the help site's *Important Retail Settings* and *Item Tax Template* and the till's code in the December release; not run on a site
---
## What you build
Settings in iVendNext Desk: an Item Tax Template at each store's rate on the store's warehouse, a template at no tax on the item groups the state exempts, and, where a state taxes by price, a lower rate below a price you set. The till reads the template and posts the tax line by line, offline too.

## Limits
- The rates are the customer's to keep: nothing looks them up (the card *sales-tax-avalara* is coming, with no date).
- A store with no tax template does not sell offline.
- Not run on a site.

## Tell the customer
Each store charges its own sales tax, line by line, with exempt items at no tax.
