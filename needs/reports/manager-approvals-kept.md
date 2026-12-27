---
id: manager-approvals-kept
title: Every approval the till asks a manager for kept, with who asked and who approved
area: reports
topic: reports-and-bi
asks: A list of every override at the till (discounts, open prices, voids, returns without a receipt) with who asked, who approved or refused, when, why and on which sale
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: discount-above-limit-approval, sales-below-list-price-audit, reason-codes, manager-approval-cap-per-day
verified: read 2026-12-27 · the record type *Retail Override Request* and the void code in release 26.12.0 (POS 3.0.0.791), and the help site's *What iVendNext offers a restaurant*; not run on a site
---
## What you build
Nothing to build: each approval the till asks for is kept as a *Retail Override Request* in iVendNext Desk, with its kind (a markdown, an open price, a void, a return without a receipt, a sale discount, a lot), the cashier, the store, the item and amount, the reason, the approver or the refusal and its reason, in person or remote, when, and the sale it was used on. Filter the list or save a report on it; export it with a role that has Export (System Manager by default).

## Limits
- Kept as records, not as a ready-made report: the columns and filters are the retailer's to save.
- A cashier who holds the right does it with no request, so nothing is listed for it; their discounts show on the card *sales-below-list-price-audit*.
- A whole sale voided with a manager's approval is listed even when *Save Voided Transaction* is off (*Approved Right* is *void-sale*), then with no sale and no amount. An approval given in person for an action of this kind keeps no reason.
- Not run on a site.

## Tell the customer
Every approval the till asks a manager for is kept: what was asked, by whom, who approved or refused it, when, and, where the till kept them, why and on which sale.
