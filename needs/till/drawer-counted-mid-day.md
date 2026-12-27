---
id: drawer-counted-mid-day
title: A manager counts a drawer during the day
area: till
topic: cash-voids-returns
asks: A spot check or surprise count: the manager does a cash audit of a cashier's drawer without closing the day
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: mid-shift-x-report, blind-counts
answer: standard
verified: run on a sandbox 2026-12-27 · release 26.12.0 (POS 3.0.0.791) through the till's own calls: a store manager counted an open till's drawer from the X-read board, 230.00 against 228.25 expected; the board then showed the count, its time and 1.75 over, and the day closed as usual. A cashier's count of their own drawer was run on 2026-12-22
---
## What you build
Works as shipped, given to the people you choose: a manager opens the *X-read*, picks a till with a drawer, selects *Count this drawer* and enters the cash. The board then shows the amount counted, the time, and how far over or under it was against what the till expected at that moment.

## Limits
- Needs *X Tape Report*, to open the board, and the right to count a shift, on the person's Retail Permission.
- Cash only, one total: not other payment methods, and not note by note.
- Only a till with a drawer whose day is open; not a suspended day.
- It records and changes nothing else: no difference is booked, and End of day is counted as usual.
- Where drawers are counted blind, a manager counting their own drawer is not shown the expected cash.

## Tell the customer
A manager can count the cash in any open drawer in the middle of the day, as one total; iVendNext keeps who counted, when, and the difference, and the day goes on.
