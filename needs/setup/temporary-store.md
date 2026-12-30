---
id: temporary-store
title: A pop-up or seasonal store, opened and closed again
area: setup
topic: companies-and-servers
asks: A pop-up or seasonal store opened for a few weeks and closed again
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: selling-from-a-van
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): a store with stock could not be disabled, nor a profile with a day open; emptied, the store and its profile were disabled, and stock sent to it was then refused. Not run: a sale at the new store's till
---
## What you build
Nothing to build: a store is a warehouse marked *Is Retail Store*, with its price list and walk-in customer, a POS Profile, a till and its cashiers. A new profile copies its payment methods and layout from the company's newest one. To close the store: send any sales rung with no connection, close every day, move the stock out, disable the profile, then disable the warehouse.

## Limits
- A store with stock on hand cannot be disabled, nor a POS Profile with a day still open. Disable the profile first: nothing stops you disabling the store while its profile is still active. History does not stop either, and the store's past sales stay in the reports.
- A disabled store takes no stock movement: a sale sent late, or a return into it, is refused. Take its returns at another store (not run).
- A new store and its till count toward the site's licence.

## Tell the customer
You open a pop-up store with its own till and stock in the back office, and close it after the season; its sales stay in your reports.
