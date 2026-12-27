---
id: own-financial-statements
title: Financial statements in your own layout
area: reports
topic: reports-and-bi
asks: Our profit and loss, balance sheet and ratios, with our own lines and headings
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: head-office-bi, finance-stays-in-your-erp
answer: standard
verified: run on a sandbox 2026-12-27 · release 26.12.0 (POS 3.0.0.791): a copy of the profit and loss template with one row renamed ran in *Custom Financial Statement* and in *Profit and Loss Statement*, the renamed row first. The shipped template was run on 2026-12-22
---
## What you build
A record in iVendNext Desk, the *Financial Report Template*: each row takes balances from accounts by category, works out a figure from other rows, or is a heading or a blank line. Six come with it: profit and loss, balance sheet and cash flow, the first two also side by side, and a set of financial ratios. Your finance person copies one and changes its rows, then picks it as the *Report Template* when running the *Profit and Loss Statement*, the balance sheet or the *Custom Financial Statement*.

## Limits
- Rows find their accounts by *Account Category*: give every account a category first, and check a new template's totals against the trial balance.
- Only where the books are kept in iVendNext: a company whose own ERP keeps the ledger reads its statements there (the card *finance-stays-in-your-erp*).
- Sales show as they are made, or once the day is closed if the company posts at shift closure.
- One company at a time; for a group of companies use the consolidated reports that also come with iVendNext Desk.
- Some countries fix the layout of filed accounts: your accountant approves the layout.

## Tell the customer
Your finance team lays out its own profit and loss, balance sheet and ratios in iVendNext Desk, with your headings and your order, and runs them for one company at a time, for any period.
