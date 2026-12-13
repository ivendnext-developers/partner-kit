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
verified: read 2026-12-13 · the help site's *What iVendNext offers a distributor* and *Bank Reconciliation*, and Desk's and the engine's code in the December release; the record types seen on a sandbox; not run: an import or a match
---
## What you build
In iVendNext Desk: a bank account for each of the company's accounts, the bank's statement imported from a CSV or Excel file with *Bank Statement Import*, which makes a bank transaction for each line, and the *Bank Reconciliation Tool*, which suggests the payment entries and journal entries that match each line and can match by reference number on its own.

## Limits
- Accounts staff work on the *Banking* page; the *Bank Statement Import* screen is a System Manager's, and adding a bank is an Accounts Manager's (read from the code).
- Statements are imported as files: a live bank feed is not offered, and none was run.
- A company that keeps its accounts in its own ERP matches its bank there (the card *finance-stays-in-your-erp*).
- Not run on a site: an import, a match.

## Tell the customer
Your bank's statement is imported into iVendNext Desk and each line is matched to the payments already recorded, with matches suggested for you.
