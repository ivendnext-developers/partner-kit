---
id: offer-approved-before-it-goes-live
title: A promotion approved before it reaches the tills
area: prices
topic: promotions
asks: A promotion entered by one person goes to the tills only after another approves it
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: offer-check-before-it-starts, price-change-approval, promotion-items-from-a-file
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
A workflow on the promotion (*Promotion Bonus Buys Master*) in iVendNext Desk, no app: its approved state sets *Active* to 1. In *Customize Form* set *Active*'s default to off and make it read-only, so that only the approval switches an offer on. The tills take active promotions only.

## Limits
- A promotion is *Active* as it comes: until the default is changed, a new one is live when it is saved.
- A till with no connection goes on with the promotions it last read, for up to 7 days.
- A workflow approves by role, not by person. What happens when an approved offer is edited is the workflow's to say: not run.
- To see the margin an offer leaves before it is approved, see the card *offer-check-before-it-starts*. A price change approved the same way is the card *price-change-approval*.
- Read in the code of release 26.12.0, not run.

## Tell the customer
A new promotion goes to the tills only after someone with your approving role has approved it.
