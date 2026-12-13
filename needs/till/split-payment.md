---
id: split-payment
title: One sale paid with two or more methods
area: till
topic: payment
asks: The customer pays part by card and the rest in cash or on another card
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
Split payment at the till: the cashier takes the amount due in parts, each by its own method, and the sale books when the parts cover it.

## Limits
- Needs a connection.
- One cash part, and only at a till with a drawer: a phone sends a cash part to a till.
- At most one loyalty part, one on-account part and one third-party payer per sale.
- Retail Setting *Split Tender Max Legs* caps the number of parts (blank means no cap).
- A quote turned into a sale is paid in one payment.

## Tell the customer
A customer can pay one sale with several methods, and it books only when fully paid.
