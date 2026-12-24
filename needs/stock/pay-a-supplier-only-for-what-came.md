---
id: pay-a-supplier-only-for-what-came
title: A supplier is not paid for goods that did not come
area: stock
topic: moves-and-orders
asks: When a delivery comes short, or part of it is refused at the door, or the invoice asks more than the order's price, we do not want the supplier's invoice paid as if everything was right
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: supplier-returns-followed-to-the-credit, goods-in-inspection-and-landed-cost
verified: read 2026-12-24 · the December release's code (the invoice compared with its receipt and its order as it is saved); not run on a site
---
## What you build
Two settings in **Buying Settings** in iVendNext Desk, and no app. Untick **Bill for rejected quantity in Purchase Invoice**: an invoice made from the goods receipt for more than was accepted is then refused. With **Maintain same rate throughout the purchase cycle** ticked, set **Action if same rate is not maintained** to *Stop*: an invoice at another price than the order's or the receipt's is refused, where *Warn* only shows a message.

## Limits
- The invoice must be made from the goods receipt: one linked to the purchase order alone is not compared with what came.
- *Stop* also refuses a goods receipt at another price than its order's: correct the order first, or name a role under **Role allowed to override stop action**.
- It holds the payment back. Nobody asks the supplier for the missing goods: the card *supplier-returns-followed-to-the-credit* does that, with a claim followed to its credit.
- Goods refused at the door count when they are typed in **Rejected Quantity** on the receipt, in Desk.

## Tell the customer
Your accounts cannot book a supplier's invoice for more than the store accepted, or at another price than you agreed, unless somebody you name allows it.
