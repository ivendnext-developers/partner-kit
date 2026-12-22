---
id: no-placeholder-price
title: No line sold at a placeholder price
area: till
topic: limits-on-a-sale
asks: No line at a placeholder price such as 0.01
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/till_guard.md
sample: samples/s23_till_guard
request: -
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791), our listed app Till guard rules 1.3.4 through the till's own check before payment: a line at the amount set was refused, with *Correct its price before the sale is paid*; the free line read on the app's card
---
## What you build
Our listed app Till guard rules (free) has it as a setting, *A line priced at or below this is refused*. In an app of your own, your service answers the check before payment and refuses a sale while any line carries the placeholder price, with your own sentence.

## Limits
- Answered when the cashier presses Checkout, not when the line is entered.
- A line at or below the amount is refused, except a free line.
- If our app's service does not answer, or the till is offline, the sale goes on unchecked and is flagged for review.

## Tell the customer
A sale with a line at the placeholder price cannot be paid; the cashier is told to correct the price first. An offline till does not check.
