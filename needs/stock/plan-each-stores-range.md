---
id: plan-each-stores-range
title: Plan each store's range item by item, and let the ordering follow
area: stock
topic: who-sees-stock
asks: Decide which items each store or group of stores sells, from when to when, with one approval, and start and stop their reordering from the plan; buy the first quantity by color and size, in packs, or as a total shared among the stores
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/assortment_planning.md
sample: samples/s94_assortment_planning
request: -
related: range-by-store-cluster, split-a-delivery-among-stores
verified: 2026-12-25 · laptop (543 tests, 386 of 386 canaries RED) · our test bench, on the code of release 27.1.0 (a new style with a color and a size its similar item never sold; launch week; a stop on a row at 0; two rows at one store; a change taken back, rejected and canceled; a store moved between clusters; a second approver added in the workflow's form; 1,800 levels stopped and read back; the planning page as planner, approver, reader and a planner kept to two stores; 2,000 items by five clusters; a first order by color and size through its requests, orders, receipts and transfers, in one step and in two; a draft deleted, an order closed short; two changes for one item; 22 stores by 210 sizes; an update from 0.2.0 with a change waiting; 600 lines of 22 stores typed on the view Buy; packs; one store's own sizes; a store that follows its cluster again; a total shared by sales against a hand sum; the values of 6,000 styles to filter by)
---
## What you build
Record types in iVendNext Desk, your manifest's own: store clusters, the range, changes to it, the lines of a change, and a notice for each store. A page in Desk shows a category with the clusters across the top and last season's sales beside each choice; every press is a line of a change. A button works a change out from the retailer's own report *Reorder Levels by Store*, a workflow has it approved, and your service starts and stops the reorder levels on their days.

## Limits
- It needs release 27.1.0.
- It plans a style whole or one color of it, never one size, and works out no reorder quantity.
- A first order is a draft for a buyer to submit. A size that sold out last season is counted by how much of the time it was in stock; where it sold too few to go by, it is marked and the planner types its share.
- It places no order. *Replenishment* drafts each store's request for a buyer to submit, the site submits its own daily requests, or a buyer orders by hand.
- An item outside a store's range can still be sold at its till.

## Tell the customer
You decide what each store sells and from which day. Once a change is approved, each new item that has a similar item with sales gets its reorder level in time, and the change names any that do not. Items that leave stop being ordered, and each store with an e-mail address is told. For a launch you type how many each store gets, in units or in your supplier's packs, or a total that the app shares among them by what each sells: the app shows the sizes beside it and drafts the requests.
