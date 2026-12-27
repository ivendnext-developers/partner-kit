---
id: pay-an-account-at-the-till
title: An account customer pays what they owe at the till
area: till
topic: payment
asks: Receive a payment on account: a trade customer comes in and pays their outstanding balance or some invoices at the counter
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: account-customers-and-credit-limits, debtors-statement, prepaid-deposit-accounts
answer: standard
verified: run on a sandbox 2026-12-27 · release 26.12.0 (POS 3.0.0.791) through the till's own calls: 120.00 in cash on an account that owed 100.00 settled the invoice and left 20.00 as an advance; a payment by two methods, and one put on account, were refused
---
## What you build
Works as shipped: from the customer's page the cashier selects *Take a payment*. The till lists the unpaid invoices, oldest first (sales on account and invoices the back office billed), splits the money over them from the oldest, and shows the split before it is taken. Money over the total becomes an advance on the account.

## Limits
- Any cashier can take one: no right limits it.
- The till says how many invoices it cannot take and where they are paid: order balances on Orders, the rest in the back office.
- The cashier can leave a disputed invoice out; the money then goes to the others.
- A phone or tablet with no cash drawer takes the card, not the cash: cash is paid at a till with a drawer.
- Card, cash or cheque only, and online only. One payment by one method: not split. By cheque the number is asked for. An account payment cannot be put on account.
- Run: cash on one invoice, with the rest kept as an advance. Read only: several invoices oldest first, card, cheque, an invoice left out.

## Tell the customer
Account customers pay their invoices at the counter by card, cash or cheque: the cashier sees what is owed, takes the payment, and the oldest invoices are settled first.
