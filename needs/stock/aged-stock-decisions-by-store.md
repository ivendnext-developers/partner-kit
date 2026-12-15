---
id: aged-stock-decisions-by-store
title: Each store decides on its aged stock, head office approves, every step followed up
area: stock
topic: alerts-and-reorder
asks: A daily list of each store's stock older than its category allows, the store's proposed treatment (mark down, transfer, return, write off, keep) approved by head office, and an owner, a date and an overdue alert for each step
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/aged_stock.md
sample: samples/s75_aged_stock
request: -
verified: 2026-12-16 · laptop (27 tests, 20 of 20 canaries RED) · our test bench, v16 (stock received 200 days back: the store's review listed from Stock Ageing, proposed and approved, the actions and their draft stock entries made, one finished by its submitted draft and one by its closed to-do, the next review leaving them off)
---
## What you build
A daily *Review* per store, your manifest's own, listing the items with stock older than their item group's days (from the site's own *Stock Ageing*, run once per store and number of days), moved by a workflow: the store proposes a treatment per line, head office approves or sends it back. Each approved line that needs doing becomes an *Action* with an owner, an act-by date and a to-do; transfers and write-offs are drafted as stock entries for a person to submit, and an overdue action e-mails its owner.

## Limits
- The app submits nothing: a person submits each draft.
- A markdown is done the retailer's usual way; a supplier return is not drafted.
- No stock value on the lines.

## Tell the customer
Every store's decision on its old stock is recorded, approved by head office and followed to its end, with each store seeing only its own stock; nobody mails lists any more.
