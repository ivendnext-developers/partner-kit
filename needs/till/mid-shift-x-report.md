---
id: mid-shift-x-report
title: The day's figures so far, printed before the close
area: till
topic: cash-voids-returns
asks: Print an X report: what each till should hold so far, without closing the day
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: blind-counts, drawer-counted-mid-day
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
The till's *X-read* board shows every open till at the store with the expected amount per payment method, the till's total, drawer movements and cash counted against expected; *Print X report* prints one till's figures, worked out exactly as the close works them out. It closes and posts nothing; on the same board someone with the right may count a drawer (the card *drawer-counted-mid-day*).

## Limits
- Set the POS Profile's *X Report Format* (the engine ships *X Report 3"*); without it the till asks for an admin.
- Needs the *X Tape Report* right; without it a manager approves, in person, one X report of the cashier's own till.
- Any time a day is open and the till online; refused once the day is closed and while a drawer count is under way.
- Where drawers are counted blind, a cashier cannot print their own till's X report; a manager can print a colleague's.
- *Suppress all prints* on the profile blocks it too.

## Tell the customer
A manager prints each till's figures so far at any time in the day, worked out the same way as the close, without closing anything.
