---
id: aged-stock-decisions-by-store
title: Old stock sent to a store that sells it, decided by each store, approved, followed up
area: stock
topic: alerts-and-reorder
asks: A daily list of each store's stock older than its category allows, with a store that sells it and how many it could take, the store's proposed treatment (mark down, transfer, return, write off, keep) approved by head office, and an owner, a date and an overdue alert for each step
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/aged_stock.md
sample: samples/s75_aged_stock
request: -
verified: 2026-12-24 · laptop (91 tests, 69 of 69 canaries RED) · our test bench, v16 (44 kinds of sale counted from the ledger beside a hand count; four stores' old stock shared out once over two stores that sell it; drafts for what was left when some was sold meanwhile; the update from 0.1.0; a step of the retailer's own in both workflows)
---
## What you build
A daily *Review* per store, your manifest's own, listing the items with stock older than their item group's days (from the site's own *Stock Ageing*, run once per store and number of days), moved by a workflow. Each line also suggests a store that sells the item and how many it could take, each store's room given out once over the chain. The store proposes a treatment per line, head office approves or sends it back. Each approved line that needs doing becomes an *Action* with an owner, an act-by date and a to-do; transfers and write-offs are drafted as stock entries for a person to submit, for no more than the store still has, and an overdue action e-mails its owner.

## Limits
- The app submits nothing: a person submits each draft.
- A markdown is done the retailer's usual way; a supplier return is not drafted.
- No stock value on the lines.
- A store is suggested for old stock only, not for best sellers that run low.

## Tell the customer
Old stock goes to a store that still sells it, and no store is sent more than it can sell. Every store's decision is recorded, approved by head office and followed to its end, with each store seeing only its own stock; nobody mails lists any more.
