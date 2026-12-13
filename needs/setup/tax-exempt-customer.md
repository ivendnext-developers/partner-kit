---
id: tax-exempt-customer
title: A customer who pays no sales tax
area: setup
topic: tax
asks: A reseller or exempt organisation buys without sales tax
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: sales-tax-by-store-and-item
verified: read 2026-12-13 · the help site's *What iVendNext offers a distributor* and *Tax Category* and the till's code in the December release; not run on a site
---
## What you build
Settings in iVendNext Desk: a tax category such as *Exempt* on the customer, and a Tax Rule that leads that category to a sales tax template at 0%. With the customer on the sale, the till posts no sales tax.

## Limits
- Only at a store whose POS Profile and warehouse carry no tax template: a store taxed from its warehouse's template (the card *sales-tax-by-store-and-item*) still taxes this customer, and a store with no template does not sell offline.
- The exemption follows the customer record: the customer must be on the sale.
- Keeping the customer's exemption certificate is the customer's own process.
- Offline: not run.
- Not run on a site.

## Tell the customer
Exempt customers are charged no sales tax once they are on the sale, at a store set up for them, such as a trade counter.
