---
id: marketplace-amazon
title: Selling on Amazon from the stores' stock and prices
area: integrations
topic: online-shops-and-orders
asks: Our Amazon.com or Amazon.ca seller account's orders come in, and our stock and prices go to our Amazon listings
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_marketplaces = Amazon
verified: read 2026-12-13 · the App library's Amazon card; not run on a site
---
## What you build
Our Amazon connector, an App library app sold by key. Every five minutes it brings each new Amazon order in as a sales order with Amazon's own prices and tax, for the store to pick, pack and deliver, or with its delivery note and invoice when Amazon ships it. It sends the free stock of the chosen warehouses, less a buffer, and the prices to the customer's listings, and checks each Amazon settlement against the invoices.

## Limits
- Ask us which release carries it for the customer before you quote it: each connector is proved against the customer's own system before it goes live.
- Amazon.com and Amazon.ca only.
- It updates listings that already exist on Amazon; it creates none.
- An order waits until Amazon releases its prices; a cancelled order cancels its sales order.
- Settlement differences are recorded for a person to review; Amazon's fees and payouts are not posted to the books.
- Amazon asks the seller to give iVendNext access again after 365 days.

## Tell the customer
Orders from your Amazon.com or Amazon.ca seller account arrive as sales orders against your stores' stock, and your stock and prices go to your existing Amazon listings; settlements are checked against your invoices.
