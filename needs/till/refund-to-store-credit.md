---
id: refund-to-store-credit
title: A refund paid out as store credit, spent at any store
area: till
topic: cash-voids-returns
asks: Pay a refund as store credit the customer spends later, at any of our stores
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: exchange-in-one-visit, store-wallet-at-till
verified: read 2026-12-13 · the help site's *Returning With a Receipt* and the till's code in the December release; not run on a site
---
## What you build
Nothing to build: on the till's profile, allow *Store credit* for returns, and set up the store-credit item (a gift-card item with *Use as Store Credit*). The till then issues a store-credit card with a real balance for the refund, or for each part of a split refund, and the customer spends it as a payment at any later sale.

## Limits
- Store credit is issued and spent online only.
- A refund split over two store-credit parts makes two cards, both shown to the cashier.
- Which payment methods a refund may go back to is set on the profile; the card *refund-by-the-sales-own-methods* narrows it further.
- Not run on a site.

## Tell the customer
A refund can be paid as store credit the customer spends at any of your stores.
