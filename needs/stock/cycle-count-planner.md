---
id: cycle-count-planner
title: Each store gets a weekly list of items to count, released by head office
area: stock
topic: counts
asks: Cycle counts with items suggested by the system or specified by head office, started by head office, and an automatic count request for items with negative stock
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/cycle_count_planner.md
sample: samples/s82_cycle_count_planner
request: -
related: count-tolerance-and-recount
verified: 2026-12-24 · laptop (62 tests, 42 of 42 canaries RED) · our test bench, v16 (a weekly list per store, released, given to the store's counters as a request that nobody can submit, the difference shown, the request cleared after a week; 40 stores in one run; a store of 30,000 items; the workflow with a step of the retailer's own before and after the release)
---
## What you build
A weekly *Count list* per store, your manifest's own: items with negative stock first, then the most stock value not asked for or counted for longest. A person releases it in a workflow, or makes a list of chosen items by hand. Your service turns a released list into a count request on the store's iVendNext Handheld (a draft stock count that can't be submitted), clears it after a week and shows which items had a difference.

## Limits
- A count posts at once from iVendNext Handheld: nothing is held for approval.
- An item that matched and one nobody counted both read *No difference posted*.
- Items tracked by serial number or batch are not on the lists.

## Tell the customer
Every week each store has a short list of what to count on its handheld, chosen from its own stock and released by head office, and head office sees which items were wrong and by how much.
