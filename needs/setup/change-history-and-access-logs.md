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
verified: read 2026-12-13 · the framework's code in the December release; not run on a site
---
## What you build
*Track Changes* on each record type whose history matters, in iVendNext Desk; exports, prints and report views go to the access log, sign-ins to the activity log and deletions to the deleted documents list.

## Limits
- History is kept only on record types with *Track Changes* on.
- The security system pulls the logs over the API; nothing is pushed.

## Tell the customer
Who changed what, who exported or printed, and who signed in are kept in iVendNext; your security system reads them over the API, which is its own to set up.
