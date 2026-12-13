---
id: overdue-reminders-and-receivables-ageing
title: Reminder letters for overdue invoices, and the receivables ageing
area: reports
topic: reports-and-bi
asks: Reminder letters to customers whose invoices are overdue, and an ageing of what each customer owes
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/04_configure_first.md
sample: none
request: -
related: debtors-statement, invoices-on-payment-terms, finance-stays-in-your-erp
answer: standard
verified: run on a sandbox 2026-12-13 · POS 2.1.0.749 · a dunning letter made from an invoice 15 days overdue, saved with and without a Dunning Type, submitted; the Accounts Receivable report put the invoice in its first ageing range (e-mailing a letter and a fee: see Limits)
---
## What you build
In iVendNext Desk: a Dunning (a reminder letter) made from an overdue sales invoice with *Create*, *Dunning*, listing the customer's overdue amounts, and the standard Accounts Receivable report, aged by due date in ranges you set. A Dunning Type (first notice, second notice) fills in the letter's text, a fee and interest.

## Limits
- Letters are made one at a time by a person; nothing makes or sends them on a schedule (read from the code).
- A Dunning Type is optional: the sandbox saved a letter without one. The company's default type is used when the letter is made from the invoice (read).
- A letter goes by the form's e-mail through the site's outgoing e-mail: not run. A fee or interest needs an income account before the letter is submitted (read).
- The statement of accounts is the card *debtors-statement*.
- A company that keeps its accounts in its own ERP chases its debts there (the card *finance-stays-in-your-erp*).

## Tell the customer
A person makes a reminder letter from each overdue invoice in iVendNext Desk, with the wording of its reminder stage; there is no automatic run. The receivables report ages what each customer owes.
