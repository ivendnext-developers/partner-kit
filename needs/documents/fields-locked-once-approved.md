---
id: fields-locked-once-approved
title: Fields locked once approved
area: documents
topic: approvals
asks: Fields cannot be changed once the document is approved
status: ready-with-limits
door: save-rules
blocked-by: -
recipe: contracts/pages/save_rules.md
sample: none
request: -
verified: read 2026-12-18 · the save rules contract and the till's save rules code in release 26.12.0 (iVendNext POS v3.0.0.791: the kind, and a till sale or day close only flagged); not run on a site
---
## What you build
A save rule of kind *locked in state*, held on every save.

## Limits
- On a till sale and the till close a save rule only flags, never refuses.

## Tell the customer
Once approved, the locked fields cannot be changed.
