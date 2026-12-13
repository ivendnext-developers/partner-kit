---
id: offline-trading
title: The till keeps selling when the connection drops
area: till
topic: till-screen
asks: The till keeps selling when the connection drops, and sends the sales when it is back
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: items-sold-only-online
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
Nothing to build: every till keeps selling offline. When the connection is back, the cashier presses *Send now* to send the sales; nothing is sent on its own.

## Limits
- Offline the till takes cash or a card on the bank's own machine, one payment per sale.
- Refused offline: returns, gift cards and balances, on account, other currencies, and discounts or charges a manager approves.
- Promotions are priced from a copy up to 7 days old; coupons only with Retail Setting *Take Coupons Offline* on.
- Items marked to sell only online are refused (the card *items-sold-only-online*).
- The customer gets a provisional slip (the card *final-receipt-offline*).
- Prices and tax older than Retail Setting's *Catalog Staleness Horizon* (72 hours) are not sold from; a till that has not checked in for 24 hours cannot start offline.
- Also online only: layaway, quotes, held sales, cash in and out, tips, and clocking in (each its own card).

## Tell the customer
Every till keeps selling through an outage, cash or card on the bank's own machine; when the line is back the cashier sends the sales with one press.
