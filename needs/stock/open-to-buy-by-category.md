---
id: open-to-buy-by-category
title: Show what is still open to buy, by category and month
area: stock
topic: moves-and-orders
asks: Work a buying budget out for each category and month from last year's sales, keep it, and show each morning what is left of it after what has arrived and what is ordered and still to come; say before a buy is approved whether it passes the budget
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/assortment_planning.md
sample: samples/s94_assortment_planning
request: -
related: plan-each-stores-range, a-week-by-department-and-store
verified: 2026-12-26 · laptop (688 tests, 515 of 515 canaries RED) · our test bench, on the code of release 27.1.0 (a month against a hand sum: a line part received, a rejected unit, goods sent back with the order open and closed, rejects sent back, an order closed short, one late, a receipt with no order, goods booked in on the supplier's invoice, an order on hold and one in another currency; a category and one under it; a first order from draft to receipt; a hundred orders nobody closed; prices for a case, in another currency and none; two companies; budgets typed, pasted and imported; last year at cost for three categories against a hand sum and the site's own reports; a season's planned intake as a spreadsheet works it; a chain in its first year, and a company that has sold nothing; 3 million stock ledger lines; 12,000 open order lines and 400,000 receipt lines; as planner, approver, reader and a reader kept to one store)
---
## What you build
A page in Desk with categories down and months across. A planner types a budget in a cell or pastes a block, and under it stands what is open. Your service reads the orders and receipts each time the page opens. Each figure opens the orders behind it. A second view makes the budget: planned sales, from the same months last year and one percentage or typed; the weeks of stock to end with; and the planned intake that follows, used as the budget with one press.

## Limits
- It needs release 27.1.0.
- It is at cost, before tax, and for the whole chain, not for one store.
- It counts the orders and receipts kept in iVendNext. An order raised in another system counts once it is there.
- It makes a budget by category and month, from last year and one percentage. It is no forecast, and it plans no markdowns and no single store. How a week went by store beside the plan: the card *a-week-by-department-and-store*.
- A chain in its first year on iVendNext has no last year here: it types or pastes its planned sales.
- It stops no order.

## Tell the customer
You work out each category's budget for each month from last year's sales, or type it. Every morning you see what has arrived, what is still to come, what is late and what you can still buy, and you can open the orders behind each figure. Before a new buy is sent for approval, it says whether it fits. You copy the whole budget into a spreadsheet as one table. The figures come from the orders and receipts you already keep.
