---
id: report-with-our-own-columns
title: One of iVendNext's reports with the retailer's own columns
area: reports
topic: reports-and-bi
asks: Change a report to our own columns, and keep the change after an update
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/shop_reports.md
sample: none
request: -
related: run-a-shop-report, sales-and-takings-by-store, list-columns, own-financial-statements
verified: read 2026-12-24 · the report screen's *Add Column* and *Save* in release 26.12.0, and the help site's *Add columns in Standard Report and Export*; not run on a site
---
## What you build
The retailer's own copy, made on the report's screen in iVendNext Desk: **Add Column**, then **Save** under a new name. An update leaves the copy as it is. The recipe has a worked example, and the other two ways: a report of your own in a manifest, and your service's own page.

## Limits
- A column comes from a record that the report already names on its rows (the item, the customer, the supplier): any field of it, one you added included.
- A new figure cannot be added this way, and neither can a changed calculation: your service reads the report and works it out.
- System Manager or Report Manager saves the copy, with a role that opens the report.
- A column that iVendNext adds to its own report later does not appear in the copy until you make the copy again.

## Tell the customer
You keep our reports with your own columns under your own name, and an update does not undo it.
