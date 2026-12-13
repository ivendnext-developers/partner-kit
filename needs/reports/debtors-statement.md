---
id: debtors-statement
title: A statement of what each customer owes
area: reports
topic: reports-and-bi
asks: A statement of what each customer owes, printed and sent on a schedule
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/04_configure_first.md
sample: none
request: -
related: overdue-reminders-and-receivables-ageing, invoices-on-payment-terms
verified: run on a sandbox 2026-10-16 · POS 2.0.0.647 · a statement for one customer with two sales rendered as a one-page PDF; with ageing on it failed; a schedule saved with no sender; not run: any send, ageing on another site; read 2026-12-13 · the help site's *What iVendNext offers a distributor* and the Process Statement Of Accounts record in the December release
---
## What you build
The standard *Process Statement Of Accounts*: pick the customers one by one, or fetch them by customer group, territory, sales partner or sales person; choose the layout, the dates, the frequency (daily to quarterly) and the sender; the site makes the PDF and can e-mail it, with copies to others.

The statement is either the customer's ledger for the dates (opening, each sale and payment, closing) or their open invoices as on a date, with a letter head and your terms.

## Limits
- The plain statement rendered (opening, each sale, closing). With ageing switched on, the same statement stopped with a server error on this sandbox, though the receivables report ran: run it on the customer's site before you promise the ageing.
- The open-invoices form, the fetch by group and the copies are read from the record, not run.
- The schedule sends through the site's e-mail queue, from the sender account chosen on the statement or else the user, so the site needs an outgoing e-mail account that is switched on (read from the code, not run: both sandbox accounts are off and no mail was tried).
- A customer with no e-mail address is skipped by the send (read from the code).

## Tell the customer
Each customer's statement is a PDF made on demand, as a ledger (the list of open invoices: not run), and can be e-mailed on a schedule once the retailer's outgoing e-mail is set up; we have not run a send.
