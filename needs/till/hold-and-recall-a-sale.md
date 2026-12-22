---
id: hold-and-recall-a-sale
title: A sale put on hold and finished later
area: till
topic: till-screen
asks: Put a sale on hold while the customer fetches something, and finish it later at this till or another
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: branch-sees-own-stock
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791) and notes; not run on a site
---
## What you build
Held sales at the till, switched on with Retail Setting *Enable Suspend / Recall Transactions*: the cashier holds the basket, and a till in the same store recalls it later; a held sale can be offered to a colleague and its slip printed.

## Limits
- Each cashier needs the *Suspend / Recall* right; deleting a held sale needs *Delete Suspended Transaction* and a reason.
- A held sale is recalled in its own store. With *Use Inter Store transactions* on in Retail Setting, every retail store in the company can list and recall it; cancelling and printing stay with its own store.
- A held sale carries no payment, and holding needs a connection.
- On recall, discounts follow the rules in force then, and serial and batch numbers are scanned again.
- A gift card cannot be held.
- Two ticks, both off by default: *Refuse End of Day While Sales Are Held* in Retail Setting keeps a day open until that day's held sales are finished or deleted; *Scan every line before Hold* on the POS Profile makes the cashier scan each line that was typed or picked before the sale is held.
- Not held, only left in the basket: End of day asks the cashier to finish or void it (from 26.12.0).

## Tell the customer
A cashier can put a sale on hold and a till in the same store can finish it later, priced as it is then; across stores once inter-store selling is on.
