---
id: marketplace-amazon
title: Selling on Amazon from the stores' stock and prices
area: integrations
topic: online-shops-and-orders
asks: Our Amazon.com or Amazon.ca seller account's orders come in, and our stock and prices go to our Amazon listings
status: not-yet
door: request
blocked-by: product-work
recipe: guide/10_integrations.md
sample: none
request: -
verified: read 2026-12-18 · the help site's *Which systems connect today* (*Coming soon*, page checked 13 Dec, unchanged at 18 Dec) and the App library's Amazon card; not run on a site
---
## What you build
Nothing yet: our Amazon connector is *Coming soon* on the help site's *Which systems connect today*, with no date, and cannot be added to a site until that page marks it *Available*. As built today, every five minutes it brings each new Amazon order in as a sales order with Amazon's own prices and tax, for the store to pick, pack and deliver, or with its delivery note and invoice when Amazon ships it. It sends the free stock of the chosen warehouses, less a buffer, and the prices to the customer's listings, and checks each Amazon settlement against the invoices.

## Limits
- **Ask us:** whether it will be released in time for the customer's go-live; what it does can still change before its release.
- As built today: Amazon.com and Amazon.ca only.
- As built today: it updates listings that already exist on Amazon; it creates none.
- As built today: an order waits until Amazon releases its prices; a cancelled order cancels its sales order.
- As built today: settlement differences are recorded for a person to review; Amazon's fees and payouts are not posted to the books.
- As built today: Amazon asks the seller to give iVendNext access again after 365 days.

## Tell the customer
Our Amazon connector is coming, with no date yet; until then a partner brings Amazon orders in and sends stock with an outside app (the card *own-online-shop*).
