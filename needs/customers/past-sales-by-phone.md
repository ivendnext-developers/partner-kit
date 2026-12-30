---
id: past-sales-by-phone
title: A customer's past sales, found by their phone number
area: customers
topic: history-and-crm
asks: Find what a customer bought before by typing their phone or mobile number: their purchase history
status: ready-with-limits
answer: standard
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: customer-history-on-till, returnable-days-and-final-sale, old-receipts-from-head-office
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791), as a cashier: a customer found by the number typed four ways (with brackets, with the country code, its last four digits), the customer's card with the sale on it, the sale opened with its date, items, payment and who served, and *Find a sale* by a customer's name listing eleven sales
---
## What you build
Nothing to build. The cashier types the phone number in the till's customer search and opens the customer's card: it lists the last 10 sales, each with its first item, number, store and amount. A sale opened from it shows its date, its items, how it was paid and who served. For older sales the cashier types the customer's name in *Find a sale*.

## Limits
- The card lists ten sales. *Find a sale* goes back over every date, by name and not by phone.
- Sales from an older system are there only if they were loaded.
- Only sales rung with the customer on them: a sale to the walk-in customer is on nobody's card.
- It needs a connection.
- To return goods with no receipt, the till has another search, by phone or the card's last digits. It looks back 30 days and needs its own right or a manager's approval.
- The discount on each line, or a trend, is a page of your own (the card *customer-history-on-till*).

## Tell the customer
Any cashier types a customer's phone number at a connected till and sees that customer's last ten sales, each with its items, its payment and who served.
