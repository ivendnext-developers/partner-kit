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
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791), at the till on 30 December: given on the day, in the week (a birthday on Monday 28 December, not on Sunday 27) and in a window of 5 days before and 7 after; given again on a second sale the same day; not given to a customer with no date
---
## What you build
Nothing to build: the *Customer Special Days* table on a promotion in iVendNext Desk. Choose *Birthday* or *Anniversary*, and how long it runs: the day, the week, the month, or so many days before and after. The till gives the offer to a customer whose date falls inside.

## Limits
- The dates are the customer's *Date Of Birth* and *Date Of Anniversary*, which iVendNext Loyalty brings: without that app the offer never applies.
- The till's new-customer sheet does not ask for the dates: they are entered in Desk or loaded.
- Not given by a till with no connection.
- A week runs Monday to the next Monday, both counted. Neither a week nor a window of days crosses the year end: on 30 December a customer born on 3 January got nothing.
- Given on every sale inside the window. *Apply Once Per Customer* gives it once ever, not once a year (read, not run).
- A greeting each year is not this.
- In a year with no 29 February, such as 2027, a customer born on that day gets no promotion at all, of any kind, on a sale at a store with an active birthday or anniversary offer. The fault is reported.

## Tell the customer
With iVendNext Loyalty, a connected till gives your birthday offer to a customer whose date of birth is on record, on every sale in the day, week or month you choose (a week does not run across New Year).
