---
id: quotation-follow-up-before-expiry
title: Open quotations followed up before they expire
area: customers
topic: history-and-crm
asks: Remind us to call the customer before a quotation given at the counter expires, and list the open ones by expiry date
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: run on our test bench 2026-12-16 · POS 2.1.0.0 on v16 · two quotations saved at the till; the saved report listed both, soonest first; the Notification picked the one due in 3 days and its e-mail was addressed to the cashier who saved it; one cancelled at the till left both
---
## What you build
Nothing to build. A quotation saved at the till is a POS Invoice in *Quotation* mode, a draft with Status *Open* and its own *Valid Till* date. Two things in Desk:
1. **The list.** In the POS Invoice list, filter *Transaction Mode* = Quotation and *Status* = Open, sort by *Valid Till*, and save the report view (**Save As**) for the store teams.
2. **The reminder.** A Notification on POS Invoice: *Send Alert On* **Days Before**, *Reference Date* **Valid Till**, *Days Before or After* 3, *Condition* `doc.transaction_mode == "Quotation" and doc.status == "Open"`, and a recipient with *Receiver By Document Field* **owner** (the person who saved the quotation), or *Receiver By Role* (everyone holding that role, at every store).

## Limits
- The reminder is an e-mail, sent once on the day it falls due by the site's daily job; it needs the site's outgoing e-mail account. The bench measured who it picks and what it sends, not a delivered e-mail.
- It reminds once, for a *Valid Till* exactly that many days ahead: a quotation saved with fewer days to run gets no reminder.
- A quotation cancelled at the till leaves the list and its reminder is skipped; so does one converted, in full or in part (read in the till's code, not run).
- A quotation past its *Valid Till* stays *Open* and heads the list until it is cancelled at the till.
- Whoever opens the list needs a role that reads POS Invoice (Sales User does).

## Tell the customer
Every open counter quotation is listed by the date it expires, and the person who gave it is reminded by e-mail a few days before, with no app to install.
