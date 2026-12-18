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
verified: read 2026-12-18 · release 26.12.0's notes and the till's changelog at its tag; not run on a site
---
## What you build
A setting in iVendNext Desk: each advisor is a Sales Person with a commission rate. The cashier names the advisor on the sale, or on each line (release 26.12.0), and commission follows each line to the cent; the Sales Person Commission Summary report, with Sales Invoice as its document type, shows each advisor's sales and commission.

## Limits
- The report works out the commission; paying it is payroll's.
- A sale with no advisor named earns no one commission.
- Not run on a site.

## Tell the customer
Each advisor is named on the sale, and a report shows their sales and commission.
