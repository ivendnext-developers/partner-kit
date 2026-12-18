---
id: no-value-twice-in-lines
title: No value twice in a document's lines
area: documents
topic: checks-on-save
asks: The same item or code may not appear twice in one document
status: ready-with-limits
door: save-rules
blocked-by: -
recipe: contracts/pages/save_rules.md
sample: none
request: -
verified: read 2026-12-18 · the save rules contract and the till's save rules code in release 26.12.0 (iVendNext POS v3.0.0.791: the kind, and a till sale or day close only flagged); not run on a site
---
## What you build
A save rule of kind *unique in rows*, held on every save.

## Limits
- On a till sale and the till close a save rule only flags, never refuses.

## Tell the customer
A document with the same value on two lines is refused when it is saved.
