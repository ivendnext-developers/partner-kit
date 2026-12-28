---
id: run-a-shop-report
title: Run one of the retailer's own reports from our service
area: reports
topic: reports-and-bi
asks: Our service runs one of the retailer's reports, with filters, and reads the rows: an airport's concession report, say
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/shop_reports.md
sample: samples/s54_sell_through
request: -
app: none
verified: run on a sandbox 2026-10-21 · POS 2.0.0.658 · run_report on a report (59 rows); a prepared report answered nothing before a run, then prepare_report queued a run, and run_report read it by its filters and by its record name (60 rows); both runs deleted; not run: a caller naming another user, a user with fewer rights (the product's tests); concession limit added 2026-11-22, not run
---
## What you build
Your service calls `/api/method/ivendnext_mpos.api.v1.run_report` with the report's name and its filters, as Desk runs it, and reads the columns and rows. Send `ignore_prepared_report: 1` to get the rows now: iVendNext can move a report to the background after one slow run, and the call then answers no rows without it. A report too slow to wait for is queued with `prepare_report` and read when its run is done (`recipes/shop_reports.md`).

## Limits
- Without `ignore_prepared_report`, `run_report` never starts a prepared report: it answers the last finished run for those filters, or nothing. Queue a run once, then poll it.
- `run_report` reads as your service's user, with its rights, filters and User Permissions; a `user` in the call is ignored. A run named by its record name is read when your user queued it for that report, or with the read right on *Prepared Report*.
- `prepare_report` checks your user's right to run the report.
- On a version 15 site, three things differ: `run_report` reads as a `user` named in the call, a named run is read whole, and `prepare_report` checks no right. Never pass a user or a run name iVendNext did not give you.
- An airport concession report (what the retailer owes the airport, in the airport's own form) is your service reading the stores' sales this way and laying them out as that airport asks. The form and the percentage are the airport's, not iVendNext's. Not run.
- What a report shows depends on the key's user: a branch user's stock reports are fenced by some reports, not all (the card *branch-sees-own-stock*), and on release 26.12.0 *POS Sale Report* and *Tender Collection Report* show every store (the card *sales-and-takings-by-store*).

## Tell the customer
Our service reads your own reports as the user you give it, with that user's rights, and its stores where the report follows them, and reads only the background runs it queued itself. Give our user only the reports and stores it needs.
