---
id: pick-task-from-a-sales-order
title: A pick route and a pick task made from a Sales Order
area: stock
topic: moves-and-orders
asks: A stock user presses a button on a sales order, chooses who picks it and how urgent, and a pick task with a route is made
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/desk_action.md
sample: samples/s16_pick_route
request: -
verified: carried 2026-12-12 from sample S16's README · not re-run
---
## What you build
A Desk action on the submitted Sales Order, *Warehouse, Assign pick route*, hands the order to your service. The service makes a pick task, lines ordered by warehouse and then item, listed under the order. Start from sample S16.

## Limits
- The Sales Order itself does not change; the task is your own record.
- From the order list the same button runs on up to 20 orders at once, one task each.
- Your service answers within the action's timeout, at most 10 seconds.
- The sample orders lines by warehouse and item; ordering by bin needs bin data (sample S2).

## Tell the customer
A stock user presses one button on an order, chooses the picker and the priority, and the pick task appears under the order.
