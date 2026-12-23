---
id: age-check-at-scan-and-pay
title: An ID check for alcohol, tobacco and other restricted items, at the scan and at Pay
area: till
topic: limits-on-a-sale
asks: Our tills must show the cashier the customer's minimum age on alcohol, tobacco and vapes, and never let one be paid without an ID check
status: ready-with-limits
door: capture-on-event
blocked-by: -
recipe: recipes/age_check.md
sample: samples/s37_age_check
request: -
verified: 2026-10-22 · bench · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
An age on each restricted item group (or item), and a service that answers two extension points. At the scan of a restricted item, it shows the date of birth the customer must be born on or before, and one tap records *"18 or over"* on the sale as a sale detail. At Pay, it refuses a restricted line the recorded check does not cover: an item picked from a list, a check refused earlier, or a lower age.

## Limits
- No date of birth or ID number is captured: the sale records the age band the cashier confirmed.
- On a till older than build 2.1.0.698 a sale whose first item is restricted is asked twice (its first scan has no sale reference to remember); from that build the first scan carries one.
- A later, lower ask can replace a higher one on the sale (one value per sale detail); Pay then names the higher age to enter.
- Offline, or with the service down or no answer within 3 seconds at the scan (4 at Checkout), the item goes on and the sale is paid, flagged; a retailer can make the scan refuse a scanned restricted item, but an item picked at the sell screen while the till is offline goes on unasked; at Pay the check judges it if the till is online, and otherwise its own down answer applies (flagged).
- More than one app may answer the scan on one POS Profile: each whose items include this one is asked in turn, and the first that does not allow the item answers (6 seconds at most for all). 10 seconds at most for one pass of a POS Profile's checks.
- One age per item group for the whole site; selling hours by store and day (the card *restricted-items-selling-hours*), each store on its own time zone.
- No manager's override, no counter ID scanner (the till's camera reads a licence's age: the card *id-scanner-reader-at-the-counter*).
- A group under a restricted group cannot be made free of age; an age set on a template reaches its variants at Pay, but the scan asks about a variant by its own age or its group.
- The check runs on every sale the till takes payment for, a layaway's deposit and a parked sale included; an account collection has no items, so nothing is checked.

## Tell the customer
The cashier sees the date of birth to check at the scan of a restricted item, and while the app's service answers, a restricted item is not paid without a recorded ID check; otherwise the sale is flagged for review.
