---
id: code-in-set-shape
title: A code in a set shape
area: documents
topic: checks-on-save
asks: A code must follow our pattern
status: ready-with-limits
door: save-rules
blocked-by: -
recipe: contracts/pages/save_rules.md
sample: none
request: -
verified: read 2026-12-14 · the save rules page at POS build 2.1.0.801 (a rule on a till sale or close may only flag); not run on a site
---
## What you build
A save rule of kind *pattern*, held on every save.

## Limits
- On a till sale and the till close a save rule only flags, never refuses.

## Tell the customer
A code in the wrong shape is refused when the record is saved.
