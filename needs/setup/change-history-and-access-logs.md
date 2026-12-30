---
id: change-history-and-access-logs
title: Who changed what and when, and the access log
area: setup
topic: roles-and-data-rules
asks: Who changed what and when on every record, and the access log for the security team
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): a Webhook on *Version* sent a row for each change to an item, and one on *Activity Log* a row for a sign-in; one on *Access Log* a row for an export, under five minutes later; the rest read on 2026-12-13, 2026-12-18 and 2026-12-27
---
## What you build
*Track Changes* on each record type whose history matters, in iVendNext Desk; exports, prints and report views go to the access log, sign-ins to the activity log and deletions to the deleted documents list.

## Limits
- History is kept only on record types with *Track Changes* on.
- From 26.12.0, a report shows who can reach what, and a log keeps every permission change.
- The security system reads the logs over the API, or a Webhook on *Version*, *Activity Log* or *Access Log* sends each new row to it. Exports, prints and report views arrive within about 15 minutes. Deletions are read over the API, not sent.

## Tell the customer
Who changed what, who exported or printed, and who signed in are kept in iVendNext; your security system reads them over the API, which is its own to set up.
