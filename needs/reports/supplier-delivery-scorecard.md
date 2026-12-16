---
id: supplier-delivery-scorecard
title: Suppliers scored on fill rate and on-time delivery
area: reports
topic: reports-and-bi
asks: Score each supplier every month on how much of what we ordered arrived and how much arrived on time
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: run on our test bench 2026-12-16 · POS 2.1.0.0 on v16 · three purchase orders for one supplier in a month, received on time, late and short, and late in full; the month scored fill rate 84 (21 of 25) and on time by value 40, with 140 unit-days late
---
## What you build
Nothing to build: iVendNext's own Supplier Scorecard, scored each month from purchase orders and their goods receipts (iVendNext Handheld's receiving posts them too). A System Manager sets up:
1. Two **Supplier Scorecard Criteria**, *Max Score* 100: *Fill rate*, `(({total_received_items} / {total_ordered}) if {total_ordered} > 0 else 0) * 100`, and *On time*, `(({cost_of_on_time_shipments} / {tot_cost_shipments}) if {tot_cost_shipments} > 0 else 0) * 100`.
2. A **Supplier Scorecard** for each supplier: *Evaluation Period* Per Month, the two criteria at 50 each, the standings it loads. Saving it scores every month since the supplier was added; a daily job scores each month as it ends.
3. Role Permissions Manager: the buyers' role (Purchase Manager) *Read* on Supplier Scorecard and Supplier Scorecard Period. Out of the box only System Manager reads them.

## Limits
- The standings it loads act on purchase orders: below 30 a new purchase order to the supplier is refused, from 30 to 50 it warns. For a score only, untick *Prevent POs* and *Warn POs* on the scorecard's standings.
- Fill rate compares what arrived in the month with what was ordered in the month: an order placed at a month's end and received the next month scores low in one month and full in the other.
- One scorecard per supplier, set up once each.
- *On time* is by value: the share of what was due that month received by its *Required By* date. Do not use the variable *# of On Time Shipments*: it counts receipts made on or after their date.
- *Total Days Late* adds the days each late unit took, and the days still owed on what never came, if you want a third criterion.
- The criteria use the scorecard variables a site's first setup adds; if the Supplier Scorecard Variable list is empty, ask us to add them.

## Tell the customer
Each supplier gets a monthly score for fill rate and on-time delivery, worked out from your purchase orders and goods receipts, with no app to install.
