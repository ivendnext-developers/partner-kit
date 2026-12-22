---
id: email-when-a-day-closes-short
title: An email when a till closes its day short
area: reports
topic: scheduled-jobs
asks: Tell the area manager about a cash discrepancy: a till's cash is under what it should be
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: blind-counts, nightly-job
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791) and the help site's *What is new for the back office*; not run on a site
---
## What you build
A Notification in iVendNext Desk on the closing of a till's day: it is sent when any payment method of the closing is under what the till expected, to the role or person you name. The help site gives the condition to paste.

## Limits
- The cashier's shift profile needs a *Variance Allowed* above zero: at zero the till refuses a close whose total is short, and a refused close sends nothing.
- A close further off than the allowance is refused until it is counted again or the allowance is raised, so the email covers the smaller differences.
- It names the till, the date and the closing; the person opens the closing to see which payment method is short.
- A role gets the emails of every store. For one area, name its stores' tills in the condition (not run).
- Needs outgoing email set up on the site.

## Tell the customer
The person you choose gets an email, with the till and the date, for shortages up to the difference you allow. A larger shortage stops the close and sends no email unless the allowance is raised and the day closed.
