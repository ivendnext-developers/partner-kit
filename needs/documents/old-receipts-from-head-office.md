---
id: old-receipts-from-head-office
title: A customer's old receipts printed or e-mailed from head office
area: documents
topic: receipts
asks: A customer asks head office for last year's receipts: find the sales and print or e-mail them, one or many
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: reprint-receipt, receipt-by-whatsapp
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
Nothing to build. In iVendNext Desk the *POS Invoice* list holds every till sale: filter it by customer, date, store or any field, the card's last four digits among them (*Card Last4*, on the payment row). Open a sale to print or e-mail the till's own receipt (*mPOS Receipt*, the 3-inch and A4 receipts, the gift receipt). Or tick several, choose *Actions*, *Print* and a format, and get one PDF.

## Limits
- One PDF holds up to 100 sales as shipped. An administrator raises *Max Bulk Print Documents* in Print Settings, to 500 at most; more than 25 are made in the background.
- E-mail is one sale at a time, from the open sale. No button mails many.
- Retail Manager and the accounts roles print and e-mail in Desk; a cashier's role does neither there.
- A sale already printed says *Duplicate* on the 3-inch and A4 receipts. *Card Last4* is empty where the card's digits were not kept.
- At the till a cashier reprints one sale (the card *reprint-receipt*). Sales made before iVendNext are there only if they were loaded.
- Read in the code of release 26.12.0, not run. Whether the A4 receipt prints in a PDF of many was not established: try your format first.

## Tell the customer
Head office finds a customer's past sales by name, date or card digits and prints them as one file, or e-mails a receipt, without asking the store.
