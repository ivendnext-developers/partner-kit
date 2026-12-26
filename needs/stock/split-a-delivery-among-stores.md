---
id: split-a-delivery-among-stores
title: Split a delivery among the stores, and draft each store's transfer
area: stock
topic: who-sees-stock
asks: Decide how many of a delivery each store gets, size by size, from what each sells and has, with a least, a most and a part held back at the warehouse
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/assortment_planning.md
sample: samples/s94_assortment_planning
request: -
related: plan-each-stores-range
verified: 2026-12-25 · laptop (543 tests, 386 of 386 canaries RED) · our test bench, on the code of release 27.1.0 (a size split among eight stores against a hand sum, with a least, a most and a store's own maximum; 480 received with 288 asked for, as drafts and submitted; two allocations of one item; fewer there at the send; a transfer in one step, and in two, received in parts; a draft deleted, an entry canceled and amended; whole cases; 200 items for 22 stores; a step of the retailer's own before it is sent, one after, and the step given to another role; as planner, warehouse clerk and a planner kept to one store)
---
## What you build
A page in Desk on which a planner picks a receipt, or the goods a warehouse holds. Your service splits each item among the stores that have it in their range and shows what each sells, has and gets. The planner types over any figure. One press drafts a transfer for each store, and the record says what became of each.

## Limits
- It needs release 27.1.0, and a plan of which store sells which item: this sample's *Range line*.
- It follows what each store sold, and forecasts nothing.
- It drafts. Somebody at the warehouse who may see the warehouse and the store submits each transfer.
- Each size is split on its own.

## Tell the customer
When a delivery arrives you pick the receipt, and the app says how many each store should get, from what it sells and what it has. You set a least, a most and a part to keep back, see which stores get nothing and why, correct what you know better, and press once. Your warehouse finds a transfer for each store, ready to check and submit.
