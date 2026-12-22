---
id: minimum-selling-price-approval
title: Selling below the minimum price needs a manager
area: till
topic: manager-approvals
asks: Selling below the minimum price needs a manager's approval
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/till_guard.md
sample: samples/s23_till_guard
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release (the till's below-cost refusal) and the App library's Till guard rules card; not run on a site
---
## What you build
Our Till guard rules app, from the App library (free), or your own app on the same door: the check before payment compares each line's price with the item's lowest price and asks for a manager's approval when one is below it. Selling below what the store paid for the item is refused by iVendNext itself, while Selling Settings *Validate Selling Price* is on.

## Limits
- Answered when the cashier presses Checkout, not when the line is entered.
- A manager who is not the cashier approves on the till. Approval by e-mail has no door.
- The check before payment needs a connection (not run).
- A clearance below cost needs *Validate Selling Price* switched off; no approval lets one sale through.

## Tell the customer
A line below its lowest price waits at Pay until a manager approves it; a sale below cost is refused while that setting is on.
