---
id: prepaid-deposit-accounts
title: A customer's prepaid deposit spent at the till
area: customers
topic: loyalty-and-wallets
asks: A customer pays money in advance, spends it at the till, tops it up and has it refunded on request
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: code-before-account-is-used
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
The top-up is taken at the till with *Take a payment* for a named customer, and shows on the till as money on file; it is spent as an on-account sale.

## Limits
- Named customers only, and never offline.
- A customer in credit with no limit set charges up to that credit: not run.
- A refund of the deposit is made in iVendNext Desk: not run.
- Mobile-money top-ups are not matched on their own.
- A code before the balance is used is the card *code-before-account-is-used*.

## Tell the customer
Customers pay in advance and spend it at any online till; the balance shows on the till.
