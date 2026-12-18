---
id: multi-currency
title: Prices, invoices and payments in several currencies
area: setup
topic: companies-and-servers
asks: Multi-currency: price lists, customer invoices and payments in euros, pounds or dollars, with the books kept in our own currency and the exchange difference booked
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: take-cash-in-another-currency, several-companies-one-site, invoices-on-payment-terms
verified: run on a sandbox 2026-12-14 · POS 2.1.0.749 · a euro price list and a euro customer with a euro receivable account; a Desk invoice took the euro price and the latest exchange rate (1.1165) and posted in dollars; paid in full at 1.10, the invoice showed Paid and the 1.65 dollar difference was booked by itself · read 2026-12-18: release 26.12.0's notes (the store's drawer in its own currency)
answer: standard
---
## What you build
Settings in iVendNext Desk. Enable the currencies; keep the rates as Currency Exchange records (the latest one is used, and a rate can be typed on the document); add a price list in each selling currency; give each foreign customer its currency, its price list and a receivable account in that currency; give the company an *Exchange Gain/Loss* account. Invoices and payments are then in the customer's currency, the books in the company's, and the difference between the invoice's rate and the payment's is booked when it is paid.

## Limits
- A customer billed in another currency needs a receivable account in that currency: without one the invoice is refused.
- A company keeps its books in one currency; a store in another country is usually a company of its own, on its own site today (the card *several-companies-one-site*).
- The till sells in its store's currency. From 26.12.0 a store that sells in a currency other than its company's can keep its cash drawer in that currency, and its day close counts the drawer in the store's money (read, not run). Taking foreign notes at the till is the card *take-cash-in-another-currency*.
- Supplier invoices and payments in another currency: same settings, not run.
- A company that keeps its accounts in its own ERP invoices in other currencies there (the card *finance-stays-in-your-erp*).

## Tell the customer
In iVendNext Desk, price lists, customer invoices and payments can be in each customer's own currency, while your books stay in your company's currency and the exchange difference is booked when the invoice is paid; each store's till sells in its own currency. You keep the exchange rates.
