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
verified: run on a sandbox 2026-12-14 · POS 2.1.0.749 · at a store with no tax category, taxed from its warehouse template, the till priced an item with a 0% row for the customer's category at no tax for that customer and at 8.875% without one, and an item with no such row at 8.875% for both; booking the sale and offline not run
---
## What you build
Settings in iVendNext Desk: a tax category such as *Exempt* on the customer, and on each item or item group a second tax row: an Item Tax Template at 0% for that tax category, beside its normal one. With the customer on the sale, the till picks each line's row for the customer's category and posts no sales tax.

## Limits
- iVendNext Desk does not use a Tax Rule or a sales tax template: both are hidden, and tax comes from item tax templates. (The help site's distributor page still names a Tax Rule.)
- An item with no row for the category is taxed as usual, by its own template or the store's warehouse template (the card *sales-tax-by-store-and-item*), as the sandbox showed: give every item the exempt customer buys its 0% row, most simply on the item groups. An item that has the row is exempt in a store taxed from its warehouse template too (run).
- Only at a store whose POS Profile names no tax category, and, in a restaurant, whose sale's service mode names none: the store's category wins over the customer's (read in the till's code).
- The exemption follows the customer record: the customer must be on the sale.
- Keeping the customer's exemption certificate is the customer's own process.
- The till's price was run; booking the sale and offline were not.

## Tell the customer
At stores set up for it, exempt customers are charged no sales tax once they are on the sale: their tax category leads each item to a 0% rate set up in iVendNext Desk, so each item they buy needs that 0% rate.
