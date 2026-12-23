---
id: compare-items-side-by-side
title: Two or three items side by side at the till
area: till
topic: till-screen
asks: A customer is choosing between two phones, and the salesperson wants their price, stock, warranty and specifications side by side on the till
status: ready-with-limits
door: partner-page
blocked-by: -
recipe: recipes/compare_items.md
sample: samples/s86_compare_items
request: -
related: lost-sale-when-out-of-stock
verified: 2026-12-24 · laptop (65 tests, 39 of 39 canaries RED) · a demo site on release 26.12.0 (counter and tablet) · our test bench, v16 (units on hand beside the till's own, with the day open and closed)
---
## What you build
Your manifest adds one text box to the item, where the retailer types one detail a line, and one key to the till. The key opens your page as a sheet over the till. The salesperson scans the items; your service reads each one, its alternatives on hand in the store, the till's own list price and the till's own count of what is left, and the page lines the details up by name.

## Limits
- It adds nothing to the sale: the salesperson closes the page and scans the item.
- The page must be tapped once before it takes a scan.
- Counter and tablet tills. The page on iVendNext Handheld needs release 27.1.0.

## Tell the customer
A customer is choosing between two phones. Press Compare, scan both, and see their price, stock, warranty and details side by side.
