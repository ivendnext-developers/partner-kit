---
id: line-quantity-cap
title: A limit on the quantity of one item on a line
area: till
topic: limits-on-a-sale
asks: No more than 50 of one item on a line
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/till_guard.md
sample: samples/s23_till_guard
request: -
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791), our listed app Till guard rules 1.3.4 through the till's own check before payment: with the most at 3, a line of 4 was refused, naming the item and how many to take off
popular: yes
---
## What you build
Our listed app Till guard rules (free) has it as a setting, *Most of one item on a line*. In an app of your own, your service answers the check before payment and refuses a sale with a line over the limit, in your own sentence. The limit lives in one settings record the retailer edits.

## Limits
- Answered when the cashier presses Checkout, not when the quantity is typed; our app has one number for every item, not one for each. If our app's service does not answer, or the till is offline, the sale goes on unchecked and is flagged for review.

## Tell the customer
The till stops the sale at Pay when a line is over the limit and tells the cashier why. It does not stop the quantity being typed, and an offline till does not check.
