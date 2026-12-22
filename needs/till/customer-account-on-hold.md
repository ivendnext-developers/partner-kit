---
id: customer-account-on-hold
title: No sale to a customer whose account is on hold
area: till
topic: limits-on-a-sale
asks: Credit hold: block a customer, overdue or not, and stop selling to them until the office releases their account
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: account-customers-and-credit-limits, debtors-statement
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791) through the till's own calls: with *Block Customer* ticked, a cash sale to the customer was refused before any payment, and their unpaid invoices could still be read; the card's words, offline and overdue were read in the code and the help site's *The Customer View*
answer: standard
---
## What you build
A setting on the customer in iVendNext Desk: the back office ticks *Block Customer*, with a *Release Date* if it wants one. The till shows *Account on hold* on the customer's card and refuses the sale before any money moves.

## Limits
- The hold covers every sale to that customer, cash included, but not a payment on their account; the cashier can still sell the basket with no customer named.
- Offline the till does not know of the hold: it takes the sale, which is refused when it arrives, until the back office releases the account.
- The overdue limit is a different block: a customer who is only overdue past the store's limit is refused when the sale books, which on a card sale is after the card is taken: the cashier looks at *Unpaid invoices* on the customer's page first.

## Tell the customer
When your office puts a customer on hold, the tills say so and refuse the sale before any payment, until the office releases the account. An offline till still takes the sale, which is then refused when it arrives. The hold does not stop a sale with no customer named.
