---
id: line-detail-for-goods
title: One more detail on a line
area: till
topic: questions-during-the-sale
asks: One more detail on a line, for goods with no serial number
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/configure_no_code.md
sample: samples/s5_config_pack
request: -
verified: run on a sandbox 2026-12-13 · POS 2.1.0.749 · a Transaction Item Attribute with a pattern saved and listed in order among the active ones, a second refused for an order number already taken, one picking from a record type saved, then all deleted; not run: the till asking for it, a sale keeping it
---
## What you build
A Transaction Item Attribute in Desk: a name, its order (*Sequence*), *Active* ticked, and either a pattern for typed text or a record type whose records the cashier picks from. The till offers it on each line under *Item details* and keeps it with the sale.

## Limits
- A line detail is always optional: it cannot be made required.
- The pattern is checked on the till's screen only: the server accepts a value that breaks it.
- Offline, the till does not ask for it.
- Two active details cannot share an order number, and a new one is saved inactive until *Active* is ticked.

## Tell the customer
The till asks for the extra detail on each line, as an optional entry, and keeps it with the sale.
