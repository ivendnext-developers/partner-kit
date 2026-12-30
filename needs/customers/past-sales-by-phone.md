---
id: past-sales-by-phone
title: A customer's past sales, found by their phone number
area: customers
topic: history-and-crm
asks: Find what a customer bought before by typing their phone number
status: ready-with-limits
answer: standard
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: customer-history-on-till, returnable-days-and-final-sale, old-receipts-from-head-office
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791), as a cashier: a customer found by the number typed four ways (with brackets, with the country code, its last four digits), the customer's card with the sale on it, and the sale opened with its items, payment and who served
---
## What you build
Nothing to build. The cashier types the phone number in the till's customer search and opens the customer's card: it lists the last 10 sales, with the date, the store and the amount. A sale opened from it shows its items, how it was paid and who served.

## Limits
- Ten sales. For older ones, head office filters *POS Invoice* by customer in Desk (the card *old-receipts-from-head-office*).
- Only sales rung with the customer on them: a sale to the walk-in customer is on nobody's card.
- It needs a connection.
- To return goods with no receipt, the till has another search, by phone or the card's last digits. It looks back 30 days and needs its own right or a manager's approval.
- A longer history, or the discount on each sale, is a page of your own (the card *customer-history-on-till*).

## Tell the customer
Any cashier types a customer's phone number at a connected till and sees that customer's last ten sales, each with its items, its payment and who served.
