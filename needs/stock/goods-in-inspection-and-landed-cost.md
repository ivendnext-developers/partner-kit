---
id: goods-in-inspection-and-landed-cost
title: Goods checked on arrival, and freight and duty added to the stock's cost
area: stock
topic: moves-and-orders
asks: A quality check on goods we receive, and the freight, duty and clearing charges added to the cost of the stock they came with
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/04_configure_first.md
sample: none
request: -
related: receiving-and-counts-on-handheld, finance-stays-in-your-erp
verified: read 2026-12-13 · the help site's *What iVendNext offers a distributor*, *Quality Inspection* and *Landed cost Voucher*, and Desk's and the Handheld's code in the December release; not run on a site
---
## What you build
Settings and records in iVendNext Desk. Mark an item *Inspection Required before Purchase* and write a Quality Inspection for each receipt line; A receipt line with no inspection is refused; Stock Settings say whether an unsubmitted or rejected inspection stops the receipt or only warns. A Landed Cost Voucher spreads freight, duty and other charges over submitted purchase receipts by quantity, by value or by hand, and raises the received stock's cost.

## Limits
- The Handheld's **Goods Receipt PO** attaches no inspection, so it cannot post an item marked for inspection: receive those items in Desk, unless Stock Settings allow the inspection after the receipt (read from the code, not run).
- A landed cost works on any purchase receipt, the Handheld's included; it revalues the stock from the receipt's date, so the cost of goods already sold since then changes too. Add it before the month is closed (read, not run).
- A company that keeps its accounts in its own ERP books freight and duty there (the card *finance-stays-in-your-erp*); whether a landed cost reaches that ERP is for the connector's own card to say: not confirmed.
- Not run on a site: an inspection, a refusal, a landed cost.

## Tell the customer
Goods that need a check are inspected on a Quality Inspection in iVendNext Desk before they enter stock, and freight and duty are added to the cost of the goods they came with on a Landed Cost Voucher.
