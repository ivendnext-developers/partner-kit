---
id: supplier-funded-promotions
title: Supplier-funded promotions and the claim from the sales
area: prices
topic: promotions
asks: Record which supplier pays for each promotion and how, work out the claim from what sold after it ends, and see each promotion's results and clashes
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/supplier_funding.md
sample: samples/s70_supplier_funding
request: -
verified: 2026-12-23 · our test bench: an area manager's check added before the claim is sent and a state after it, in the workflow's form, every amount worked by hand (goods back, a late sale, another supplier, a cap, two suppliers on one promotion, a claim part paid) · 2026-12-21 · laptop (116 tests, 100 of 100 canaries RED) · our test bench (sixteen kinds of change between the work-out and the send, each claim sent at the amount worked by hand: goods back, orders cancelled and changed, a new rate and cap) · 2026-12-20 · our test bench (nineteen kinds of till sale, the claims worked by hand to the cent: orders handed over, changed and cancelled, returns, a markdown, the staff rate) · 2026-12-10 · our test bench (two promotions rung through the till at two stores, a part of a line returned, the claims equal to a hand count from the engine's own rows, the cap holding, the lift against a baseline day, a third promotion listed as the clash, sent, locked and agreed, 21 of 21; the library copy rehearsed)
---
## What you build
A funding record beside the retailer's own promotion (the supplier, per unit sold, a share of the discount or a fixed sum, a cap) and a Desk button whose service works out the promotion's results and clashes and, once it has ended, the supplier's claim from what the till recorded the promotion gave on each sale, returns taken off and each till order counted once. A second button on the claim works it out again before it is sent, so goods returned since are never claimed. iVendNext's own workflow agrees the claim, and a save rule locks it once sent. The retailer can add a step of their own before the send, such as an area manager's check: the button then sends from that step, and never another amount than was checked.

## Limits
- One claim a promotion, over its whole dates; a monthly claim on a long promotion is a version of your own.
- The promotion needs its start and end dates.
- The claim is a statement: the retailer's accounts book the credit note.

## Tell the customer
Once a promotion has ended, one press of Work out makes each supplier's claim from the sales, with the returns taken off and the cap applied, and one press by the buyer checks it once more and marks it sent. The buyer gives the supplier its print, and the claim stays exactly as it was sent.
