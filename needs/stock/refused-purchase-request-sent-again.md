---
id: refused-purchase-request-sent-again
title: A refused purchase request corrected and sent again
area: stock
topic: moves-and-orders
asks: A store's purchase request (a requisition, an indent) that head office rejects or refuses goes back to the store to be edited and sent again
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: approval-by-amount
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
A workflow on *Material Request* in iVendNext Desk, no app: a refused state that leaves the request a draft the requester's role may edit, and a step from it back to waiting for approval.

## Limits
- Refuse before the request is submitted: a submitted one cannot go back to a draft.
- No such workflow ships: your administrator draws its states and who may move each.
- Whether a request made on iVendNext Handheld passes through the workflow was not read: try it on a sandbox.
- Approval by amount is the card *approval-by-amount*.
- Read in the code of release 26.12.0, not run.

## Tell the customer
A refused request returns to the store, which corrects it and sends it again; nothing is typed twice.
