---
id: account-customers-and-credit-limits
title: Account customers buy on account up to their limit
area: customers
topic: customer-records
asks: Account customers buy on account up to their credit limit, with a sub-account for each branch or department
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: required-sale-details-for-some-customers
verified: read 2026-12-14 · the till's and the engine's code in the December release (the limit read from customer, group, then company; a customer past it refused even for cash); not run on a site
---
## What you build
Credit limits set in iVendNext Desk on the customer, its customer group or the company (the first one set is used), and payment on account at the till: the limit is checked before an on-account sale is paid.

## Limits
- A customer past the limit is refused every sale, cash included, until a payment on the account; sell as a walk-in meanwhile.
- On account is never taken offline: offline the till takes cash or a card on the bank's own machine.
- A branch or department is a customer of its own, with its own limit; a roll-up to a parent account: not run.
- Reviewing and changing limits stays in iVendNext Desk, or in the customer's ERP.

## Tell the customer
Account customers buy on account up to their limit at any online till, each branch with its own limit; a customer already past the limit is refused every sale until they pay on the account.
