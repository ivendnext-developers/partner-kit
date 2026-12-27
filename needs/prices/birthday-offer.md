---
id: birthday-offer
title: An offer for the customer's birthday
area: prices
topic: promotions
asks: An offer for the customer's birthday or anniversary, on the day, in the week or in the month of their date of birth
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: prices-promotions-coupons
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
Nothing to build: the *Customer Special Days* table on a promotion in iVendNext Desk. Choose *Birthday* or *Anniversary*, and how long it runs: the day, the week, the month, or so many days before and after. The till gives the offer to a customer whose date falls inside.

## Limits
- The dates are the customer's *Date Of Birth* and *Date Of Anniversary*, which iVendNext Loyalty brings: without that app the offer never applies.
- The till's new-customer sheet does not ask for the dates: they are entered in Desk or loaded.
- Not given by a till with no connection.
- A week runs Monday to Monday. A window of days around the date does not cross the year end.
- Given on every sale inside the window. *Apply Once Per Customer* gives it once ever, not once a year (read, not run).
- A greeting each year is not this.
- In a year with no 29 February, such as 2027, a customer born on that day gets no promotion at all on a sale at a store with an active birthday or anniversary offer. The fault is reported.
- Read in the code of release 26.12.0, not run.

## Tell the customer
With iVendNext Loyalty, a connected till gives your birthday offer to a customer whose date of birth is on record, on every sale in the day, week or month you choose.
