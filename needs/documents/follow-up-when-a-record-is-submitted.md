---
id: follow-up-when-a-record-is-submitted
title: A follow-up made or assigned when a record is submitted
area: documents
topic: approvals
asks: When a store closes its day or a purchase order is submitted, put a follow-up on the right person's to-do list, or keep a count and a follow-up record, without anyone doing it by hand
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/automation_flows.md
sample: none
request: -
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791): a flow an administrator added, matched on one customer, put a submitted sales invoice on the named person's to-do list within seconds · read 2026-12-18: the automation flows recipe and the release's notes
---
## What you build
From release 26.12.0 the customer's administrator adds an **Automation Flow** in iVendNext Desk: when a record is made, changed, submitted or cancelled (matched by field filters), it assigns the record to a person, sets a field, makes a record or sends a note. Example: when a store's day close is submitted, assign it to the area manager with *Review the day's close*. A partner's app can carry the same kind of flow in its manifest, from release 27.1.0, to keep its own fields and records in step, with nothing hosted (the recipe).

## Limits
- Sites on 26.12.0 or later only. On a site not yet moved, a plain Notification sends the note but assigns nothing.
- On release 26.12.0 keep a flow to the close, a goods receipt or an order, never every sale: it is matched inside the till's save. From release 27.1.0 a flow can start on a booked sale, a return or a day's close after it is saved, so it never holds the till (read, not run).
- A partner's flow writes only its own app's fields and records, never the till's sales, the ledgers or the customer's own records, and never calls an outside address.
- No schedule, date, wait or branch: a nightly job is the card *nightly-job*.
- A flow that fails ten times in a row is switched off, and the administrator who set it up is told.
- Run on a site: assigning. Setting a field, making a record and sending a note were read, not tried.

## Tell the customer
From release 26.12.0, when a store closes its day or an order is submitted, iVendNext can put the follow-up on the right person's to-do list by itself; your administrator sets it up and switches it off in Desk.
