---
id: open-to-buy-by-category
title: Show what is still open to buy, by category and month
area: stock
topic: moves-and-orders
asks: Keep a buying budget for each category and month, and show each morning what is left of it after what has arrived and what is ordered and still to come; say before a buy is approved whether it passes the budget
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/assortment_planning.md
sample: samples/s94_assortment_planning
request: -
related: plan-each-stores-range
verified: 2026-12-25 · laptop (@TESTS@ tests, @CANARIES@ of @CANARIES@ canaries RED) · our test bench, on the code of release 27.1.0 (a month against a hand sum: a line part received, a rejected unit, goods sent back with the order open and closed, rejects sent back, an order closed short, one late, a receipt with no order, goods booked in on the supplier's invoice, an order on hold and one in another currency; a category and one under it; a first order from draft to receipt; a hundred orders nobody closed; prices for a case, in another currency and none; two companies; budgets typed, pasted and imported; 12,000 open order lines and 400,000 receipt lines; as planner, approver, reader and a reader kept to one store)
---
## What you build
A page in Desk with categories down and months across. A planner types a budget in a cell or pastes a block, and under it stands what is open. Your service reads the orders and receipts each time the page opens. Each figure opens the orders behind it.

## Limits
- It needs release 27.1.0.
- It is at cost, before tax, and for the whole chain, not for one store.
- It counts the orders and receipts kept in iVendNext. An order raised in another system counts once it is there.
- It works from a budget somebody gives it. It does not make one from planned sales.
- It stops no order.

## Tell the customer
You give each category a budget for each month. Every morning you see what has arrived, what is still to come, what is late and what you can still buy, and you can open the orders behind each figure. Before a new buy is approved, it says whether it fits. The figures come from the orders and receipts you already keep.
