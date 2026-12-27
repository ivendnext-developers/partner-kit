---
id: stock-in-transit-between-stores
title: Shipments between stores still in transit, oldest first
area: stock
topic: moves-and-orders
asks: List the stock shipped between stores and not yet received in full, by age, with what came in short
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: transfers-on-handheld
verified: run on our test bench 2026-12-16 · POS 2.1.0.0 on v16 · three shipments sent against a store's request into transit, one received 4 of 6, one in full, one not at all; the saved report, run as a Stock User, listed the short one with its line and request and the one not received, not the full one
---
## What you build
Nothing to build: a saved report for the stock team. In the Stock Entry list, filter submitted entries with *Add to Transit* ticked and *Per Transferred* below 100, sort by *Posting Date* (oldest first), and add from the items table *Item*, *Qty* and *Transferred Qty*, and *Material Request* from a column's menu, **Add Column** (it is not in **Pick Columns**). Save the report view (**Save As**). A shipment not yet received shows at 0%; one received short stays, with what is still owed on its line; one received in full drops off.

## Limits
- The list names the sending store and the stock request, not the store the goods go to: a shipment goes to the transit warehouse, and the requesting store is on the request's line. Open the request to see it.
- The receiving store's own list and receiving by scan are iVendNext Handheld's (the card *transfers-on-handheld*). Nothing closes a shipment that never arrived: it stays on this list until the stock team receives what is owed (*End Transit*), for example into a warehouse kept for losses, and writes it off there (read in release 26.12.0's code on 2026-12-27, not run).
- No reminder is sent to the receiving store.
- Whoever opens it needs a role that reads Stock Entry (Stock User does).

## Tell the customer
The stock team sees every shipment between stores not yet received in full, oldest first, with the quantities still owed; the receiving stores work their deliveries on iVendNext Handheld.
