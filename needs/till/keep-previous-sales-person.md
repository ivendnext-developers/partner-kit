---
id: keep-previous-sales-person
title: The next sale keeps the previous sale's sales person
area: till
topic: questions-during-the-sale
asks: The next sale starts with the sales person of the last completed sale, splits included
status: not-yet
door: request
blocked-by: product-work
recipe: none
sample: none
request: -
verified: read 2026-12-18 · release 26.12.0 (its release notes; the POS engine at v3.0.0.1732, the till at v3.0.0.791): not in it; not run on a site
---
## What you build
Nothing a builder can add: iVendNext has no setting that keeps the last sale's sales person. A product decision for the iVendNext team.

## Limits
- **Ask us:** a Retail Setting that carries the last completed sale's sales person (and splits) into the next sale.
- Today the sale starts with the cashier, then the profile's default seller, and the cashier changes it. Try on a sandbox (not run): add the cashier as the sales person by default, or have the seller scan a badge at tender.

## Tell the customer
The till does not remember the last sale's sales person yet; the cashier changes the default at tender, and the setting is a product decision.
