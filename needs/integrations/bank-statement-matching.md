---
id: bank-statement-matching
title: The bank's statement imported and matched to the payments
area: integrations
topic: payments-and-fiscal
asks: Import our bank statement and match each line to the payments we recorded
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/04_configure_first.md
sample: none
request: -
related: invoices-on-payment-terms, finance-stays-in-your-erp
verified: read 2026-12-18 · release 26.12.0's notes (the banking page, a bank and a statement added by an accounts manager); not run on a site
---
## What you build
In iVendNext Desk: a bank account for each of the company's accounts, the bank's statement uploaded from a CSV or Excel file, which makes a bank transaction for each line, and the *Banking* page, which matches each line to its payments and journal entries, by hand or by rules that run every hour.

## Limits
- Accounts staff work on the *Banking* page; an accounts manager adds a bank and uploads a statement (release 26.12.0).
- Statements are imported as files: a live bank feed is not offered, and none was run.
- A company that keeps its accounts in its own ERP matches its bank there (the card *finance-stays-in-your-erp*).
- Not run on a site: an import, a match.

## Tell the customer
Your bank's statement is imported into iVendNext Desk and each line is matched to the payments already recorded, with matches suggested for you.
