---
id: trade-in-at-the-till
title: An old phone or tool traded in at the till against a new one
area: till
topic: till-screen
asks: A customer hands in an old phone against a new one, and the store wants to value it, take it into stock by its serial number and take the value off what the customer pays
status: ready-with-limits
door: partner-page
blocked-by: -
recipe: recipes/trade_in.md
sample: samples/s89_trade_in
request: -
related: buy-from-a-seller, store-wallet-at-till
verified: 2026-12-24 · laptop (tests and canaries) · our test bench, v16 (47 trade-ins, one receipt, one card and one opening balance at the agreed value for each one taken in, and nothing for the others; callers at the same moment; a stop in seven places; undo; the retailer's own steps) · a demo site on release 26.12.0 (a day at the till, the manager in Desk, the back office's invoice)
---
## What you build
Your manifest adds a trade-in record with an approval workflow, a price list with a value for each condition, a trade-in location and a limit on the store, and one key to the till. The key opens your page over the sale: the cashier scans the device and picks its condition. Your service makes the stock receipt at the agreed value, by its serial number, and a gift card of the same value, whose number goes on the sale. Above the limit, a store manager approves it in Desk first.

## Limits
- The credit is a gift card: a new item that is returned later is refunded the store's usual way, cash included, and never back onto the card. It is a payment, so it does not lower the tax on the new sale.
- A device that a till sold before is not sold at a till again. The back office sells it, and it is never returned against its first sale.
- Counter and tablet tills, online, and the stores of one company.

## Tell the customer
At the till, the cashier scans the customer's old phone and picks its condition, the value comes from your own price list, and the customer pays the rest. A manager approves the ones above the limit you set for each store.
