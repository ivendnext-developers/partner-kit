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
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): an offer made by a store manager was *Pending* and gave nothing at the till; the manager could not approve it; approved by another role, it was given on the next sale; rejected later, it stopped
---
## What you build
A workflow on the promotion (*Promotion Bonus Buys Master*) in iVendNext Desk, no app: its approved state sets *Active* to 1, and every other state, a refused one included, sets it to 0. In *Customize Form* set *Active*'s default to off and make it read-only, so that only the approval switches an offer on. The tills take active promotions only.

## Limits
- Offers that were active before the workflow stay active.
- A promotion is *Active* as it comes: until the default is changed, a new one is live when it is saved.
- A till with no connection goes on with the promotions it last read, for up to 7 days.
- A workflow approves by role, not by person. The role that may edit an approved offer changes it at the tills with no second approval: give that role to the approver only. That rule holds on the form in Desk only: over the API, another role that may write a promotion can still change an approved one.
- To see the margin an offer leaves before it is approved, see the card *offer-check-before-it-starts*. A price change approved the same way is the card *price-change-approval*.

## Tell the customer
A new promotion goes to the tills only after someone with your approving role has approved it.
