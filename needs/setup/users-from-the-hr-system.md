---
id: users-from-the-hr-system
title: Staff and their stores created and closed from the HR system
area: setup
topic: roles-and-data-rules
asks: Staff, cashiers and their stores created, moved and closed from the HR system
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/connected_app.md
sample: none
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
An outside app writes users and their store access over the API as HR records join, move or leave.

## Limits
- A cashier is saved only with a shift profile, a retail permission, and stores that each have a till profile.
- A leaver is disabled; users have no end date of their own.

## Tell the customer
Joiners, movers and leavers flow from your HR system into iVendNext users and their stores.
