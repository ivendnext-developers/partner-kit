---
id: invoices-on-payment-terms
title: Invoices on payment terms, with an early-payment discount
area: customers
topic: customer-records
asks: Trade customers invoiced on terms such as Net 30, or 2/10 Net 30 with a discount for paying early
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/04_configure_first.md
sample: none
request: -
related: account-customers-and-credit-limits, overdue-reminders-and-receivables-ageing, finance-stays-in-your-erp
verified: run on a sandbox 2026-12-14 · POS 2.1.0.749 · with the company's *Default Payment Discount Account* set, a 2/10 Net 30 invoice took its due and discount dates, and a payment made from it the same day took 2% off with the account filled by itself, posted the discount and left the invoice paid (13 Dec: one 45 days old was offered no discount)
answer: standard
---
## What you build
A Payment Terms Template in iVendNext Desk (Net 30; or 2/10 Net 30: 30 days, with a 2% discount valid for 10 days), set on the customer or the customer group. Each sales invoice takes its due date and discount date from it, and a payment made from the invoice on or before the discount date is reduced by the discount.

## Limits
- Set the company's *Default Payment Discount Account* first: with none, the discounted payment is refused for a missing account until one is typed on the payment's deduction row.
- The discount is offered when the payment is made from the invoice (*Create*, *Payment*); a payment typed from scratch and matched to the invoice afterwards: not run.
- The invoice showed Paid, while its payment-schedule row still showed the full amount due; tracking each term needs *Allocate Payment Based On Payment Terms* on the template (read, not run).
- A sale on account at the till: whether it follows the customer's terms, not run.
- A company that keeps its accounts in its own ERP invoices on terms there (the card *finance-stays-in-your-erp*).

## Tell the customer
Trade customers are invoiced from iVendNext Desk on their payment terms, such as Net 30 or 2/10 Net 30, and a payment made from the invoice within the discount period takes the discount once the company's discount account is set.
