---
id: cash-rounded-to-the-coin
title: Cash sales rounded to the smallest coin, card payments exact
area: till
topic: payment
asks: Our country has no 1- and 2-cent coins: round a cash sale to the nearest 5 cents and book the difference, and charge cards the exact amount
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-14 · the till's code at POS build 2.1.0.801 (the store's coin decided in one place) and in the December release, and *What's new* for build 2.1.0.796; not run on a site · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
Settings only. On 26.12.0 the cash payment method's own *Rounding Method* rounds the cash tendered. From release 27.1.0: in iVendNext Desk, give the currency its smallest coin (*Smallest Currency Fraction Value*, such as 0.05), leave rounded totals switched on, and give the company its *Round Off Account*. The till then pays a sale paid wholly in cash at the coin figure, shows a *Cash rounding* line, and the day's close books the difference to the Round Off account, as the Desk does; refunds and change in cash round the same way.

## Limits
- Not run, on either release.
- Card, store credit, gift card and split payments stay exact; only cash rounds.
- A layaway deposit keeps its own cash step for now.
- With a partner's check before payment in scope, the check sees the total before rounding, and the amount paid can differ from it by up to half a coin.
- Not run on a site.

## Tell the customer
From release 27.1.0, cash sales at the till are rounded to your smallest coin and the difference is booked to your rounding account, while cards and other payments are charged the exact amount; until then the cash payment method rounds the cash tendered.
