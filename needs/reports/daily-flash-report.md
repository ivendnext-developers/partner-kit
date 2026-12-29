---
id: daily-flash-report
title: Daily flash report, approved before it is sent
area: reports
topic: reports-and-bi
asks: Yesterday's sales by store, till, channel and tender against the day's target, last year and like-for-like, with every till's close confirmed, approved by finance before it reaches management
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/daily_flash.md
sample: samples/s68_daily_flash
request: -
verified: 2026-12-30 · laptop (210 tests, 214 canaries RED) · our test bench (four companies over a year's end, one shut on 25 December and 1 January: every flash, week and month equal to the hand count) · 2026-12-23 · laptop (95 tests, 83 of 83 canaries RED) · our test bench (29 kinds of sale and order at two stores, each day equal to the hand count to the cent; a retailer's own steps before and after the approval) · 2026-12-10 · laptop (55 tests, 48 of 48 canaries RED) · our test bench (two stores over two days and a year back, a till left open and named, targets imported and updated, the figures equal to the engine's own sums, approved and its mail queued with the print, reopened as version 2 with the earlier figures in its history, 21 of 21)
---
## What you build
One record a company and day, your manifest's own, that your service makes each morning and works out again every hour while in draft: the day's sales from the till's and the invoices' own totals (the record API's sums; a till order once, on the day it is handed over or billed), the takings by tender from the retailer's Tender Collection Report, each store against its day target and last year, and every till day not closed. A day the whole company was shut has its record too when it sold a year before, so growth on last year stays right. iVendNext's own workflow approves it, a save rule locks it, and iVendNext's own notification mails it with its print as a PDF to the people the retailer names. Reopened and worked out again, it is the next version, the earlier figures kept in its history.

## Limits
- Last year is the same weekday 52 weeks back; a retail calendar of its own is a version of your own.
- A flash is per company: every figure is in that company's currency.
- An order that the back office has delivered and not billed yet is not in the flash: it counts on the day of its invoice.
- The mail goes from the retailer's own e-mail account: a site with none sends nothing.
- The approval is not refused while a till is not closed: the flash names them, and finance decides.

## Tell the customer
Yesterday's figures are ready before anyone arrives, checked against every till's close, and management receives them only once finance has approved them; a late correction goes out as a new version, and the first one is kept.
