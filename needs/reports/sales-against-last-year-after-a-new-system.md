---
id: sales-against-last-year-after-a-new-system
title: This year's sales against last year's, after changing system
area: reports
topic: reports-and-bi
asks: Last year's sales by store, item and month kept from the old system, and compared with this year's from the first months on the new one
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/sales_vs_last_year.md
sample: samples/s93_sales_vs_last_year
request: -
related: daily-flash-report
verified: 2026-12-24 · laptop (59 tests, 58 of 58 canaries RED) · our test bench, v16 (100,000 rows loaded, cut off and carried on; 29 kinds of sale and order, each month equal to the daily flash and to a hand count, to the cent; both systems in one month; an opening balance left out; 300,000 sales at 30 stores; the staff profiles, one kept to a store; a second company in a currency with three decimals) · a demo site on release 26.12.0 (a file loaded in the browser, each staff role's comparison equal to a count by hand)
---
## What you build
Two record types in iVendNext Desk, your manifest's own. *Old system sales* holds one row a store, item and month, loaded once with Data Import. *Sales against last year* names a store or a group of stores and up to 12 months; a button on it asks your service, which adds up iVendNext's own sales and the old rows for both years and writes each item's quantity and sales beside the same month a year before.

## Limits
- It is a summary by store, item and month: no old receipt can be found, reprinted or returned from it.
- Only months that are over, and that have sales a year before, are compared; the others are named.
- The retailer makes the file from the old system, and checks its totals before that system is switched off.
- At most 12 months and 1,000 lines in one comparison.

## Tell the customer
You keep last year's figures when you change system: load the monthly sales once, and from your first full month on iVendNext you see each store and each item beside the same month a year before.
