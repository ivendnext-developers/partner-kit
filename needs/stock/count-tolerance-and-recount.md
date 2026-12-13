---
id: count-tolerance-and-recount
title: Count differences over a tolerance recounted before they post
area: stock
topic: counts
asks: Count differences above a tolerance recounted and approved before they post
status: ready-with-limits
door: document-check
blocked-by: -
recipe: recipes/document_check.md
sample: none
request: -
related: check-before-document-submit
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
A check when the count is submitted refuses it, or sends it for approval, when a difference is over the tolerance; a recount is a new count.

## Limits
- The check and the approval: not run.
- Handheld posts a count at once and has no approval step; the check on a count it sends: not run.
- Blind counts are set per store (the card *blind-counts*).

## Tell the customer
A difference over the tolerance can be held for a recount or a manager before a count made in iVendNext Desk posts; a count posted from Handheld is not held.
