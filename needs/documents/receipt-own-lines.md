---
id: receipt-own-lines
title: The retailer's own lines on its receipt
area: documents
topic: receipts
asks: Our address, tax number and returns policy on the receipt
status: ready-with-limits
door: receipt
blocked-by: -
recipe: contracts/pages/receipt.md
sample: none
request: -
verified: read 2026-12-22 · release 26.12.0's notes · read 2026-12-13: the till's and the engine's code; not run on a site
---
## What you build
The register's Receipt Header and Receipt Footer print on the shipped receipt without copying it: store settings, not a declaration.

## Limits
- Text only: no logo.
- From release 26.12.0 our own layout also names each coupon used, prints a payment's reference (a cheque's number, a mobile-money code) under its line, and leaves out tax lines that read 0.00.
- Not on the gift receipt or the offline slip.
- A retailer's own receipt layout prints them only once it is changed to do so.

## Tell the customer
The retailer's own lines print on every receipt from the register, except the gift receipt and the offline slip, and the receipt keeps our later fixes.
