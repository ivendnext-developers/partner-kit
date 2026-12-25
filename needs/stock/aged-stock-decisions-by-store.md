---
id: aged-stock-decisions-by-store
title: Old stock sent to a store that sells it, decided by each store, approved, followed up
area: stock
topic: alerts-and-reorder
asks: A daily list of each store's stock older than its category allows, with a store that sells it and how many it could take, the store's proposed treatment (mark down, transfer, return, write off, keep) approved by head office, and an owner, a date and an overdue alert for each step, with what is cancelled taken off its transfer, and what sold since each finished move or markdown
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/aged_stock.md
sample: samples/s75_aged_stock
request: -
verified: 2026-12-25 · laptop (187 tests, 146 of 146 canaries RED) · our test bench, v16 (nine finished moves and markdowns beside a hand count: 5 of 8 sold, none sold, sold out, a sale brought back, a move received in two parts, one finished today, two companies; a till order placed before the move and handed over after it; a step cancelled on a draft of three, on a draft of one and after the draft was submitted; 44 kinds of sale counted from the ledger beside a hand count; four stores' old stock shared out once over two stores that sell it; drafts for what was left when some was sold meanwhile; the update from 0.1.0; a step of the retailer's own in both workflows)
---
## What you build
A daily *Review* per store, your manifest's own, listing the items with stock older than their item group's days (from the site's own *Stock Ageing*, run once per store and number of days), moved by a workflow. Each line also suggests a store that sells the item and how many it could take, each store's room given out once over the chain. The store proposes a treatment per line, head office approves or sends it back. Each approved line that needs doing becomes an *Action* with an owner, an act-by date and a to-do; transfers and write-offs are drafted as stock entries for a person to submit, for no more than the store still has. A transfer belongs to whoever approved it, anything else to the store. A cancelled action comes off its draft; an overdue one is ticked late and e-mails its owner; each review counts the actions still open. A finished transfer says what the receiving store sold since it arrived, a finished markdown what the store sold since. One report lists every store's lines with their value at the shelf price.

## Limits
- The app submits nothing: a person submits each draft.
- A markdown is done the retailer's usual way; a supplier return is not drafted.
- The value is at the shelf price, never at cost.
- A draft with nothing left on it is marked to be deleted, by a person: the app may not delete a stock entry.
- What sold since is in units, all the store sold of the item; it says nothing of price.
- A store is suggested for old stock only, not for best sellers that run low.

## Tell the customer
Old stock goes to a store that still sells it, and no store is sent more than it can sell. Every store's decision is recorded, approved by head office and followed to its end, with each store seeing only its own stock; nobody mails lists any more. The week after, one report says what sold since each move and markdown.
