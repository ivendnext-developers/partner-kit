---
id: commission-for-each-advisor
title: Each advisor's sales and commission
area: reports
topic: reports-and-bi
asks: Each advisor or sales associate is named on the sale, and we see their sales and commission
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: run on our test bench 2026-12-19 · v16 · a till sale naming an advisor at 5% carried 8.70 on 173.91, and the report with Document Type POS Invoice, run as a Sales Manager, showed it; the report's filters read in release 26.12.0 · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag
---
## What you build
A setting in iVendNext Desk: each advisor is a Sales Person with a commission rate. The cashier names the advisor on the sale, or on each line (release 26.12.0), and commission follows each line to the cent. The **Sales Person Commission Summary** report shows each advisor's sales and commission: Document Type **POS Invoice** for till sales, **Sales Invoice** only for sales billed in iVendNext Desk.

## Limits
- Read till sales with POS Invoice. The Sales Invoice a day's close makes from a till's sales carries one rate for each advisor, the first sale's, and on a company that posts each till sale at once its own Sales Invoice repeats the sale: never add the two document types together.
- The report has no store filter: anyone with its roles (Sales Manager, Maintenance User) sees every store's advisors. Pick an advisor, or a group of advisors in the Sales Person tree.
- The report works out the commission; paying it is payroll's.
- A sale with no advisor named earns no one commission.

## Tell the customer
Each advisor is named on the sale, and a report shows their sales and commission.
