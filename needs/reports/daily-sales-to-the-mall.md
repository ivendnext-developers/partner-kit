---
id: daily-sales-to-the-mall
title: Each mall store's sales for the day, sent to the landlord every morning
area: reports
topic: reports-and-bi
asks: Our mall stores send the landlord their sales every day, because part of the rent is a share of turnover
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: run-a-shop-report, daily-flash-report
verified: run on our test bench 2026-12-19 · POS 2.1.0.0 on v16 · the saved report's file equal to the stores' own sums (a return taken off, a cancelled sale left out); orders and their deliveries left out as the day's close does, read in the code, not run; only the store and its sum in the file, the mail queued to an outside address; the same code read in release 26.12.0; not run: the mail delivered
---
## What you build
Nothing to build. Two steps in iVendNext Desk:
1. **The report.** As a System Manager, in the POS Invoice report view, filter *Document Status* = Submitted, *Date* = Timespan, Yesterday, and *Transaction Mode* not in Order, Delivery, Quotation, AR-SO (the till sales the day's close books); group by *Source Warehouse* with the sum of *Net Total (Company Currency)*; save it (**Save As**). Add a *Source Warehouse* filter for the mall stores only.
2. **The mail.** An **Auto Email Report** on it: *Based on Permissions For User*, someone who reads every mall store's sales (Accounts User does); *Frequency* Daily; *Format* CSV, XLSX, PDF or HTML; the mall's address in *Email To*; and untick *Send only if there is any data*, so a day with no sales still sends a file.

## Limits
- One figure per store: after discounts, before tax, returns taken off. A mall that also wants tax or the gross total gets a second saved report and mail.
- A gift card sold counts as a sale, and so does the sale it later pays for.
- A mall's own file layout, SFTP, an API, or each sale as it happens is a partner's build (the card *run-a-shop-report*, or the event feed).
- A sale counts on its posting date: an offline sale on the day it reached iVendNext, a return on its own day. A sale cancelled after the mail went out changes that day, and no correction is sent.
- Till sales only: invoices billed in Desk are not in it, and neither are customer orders and their deliveries (the Transaction Mode filter), which the till would otherwise count twice.
- The mail goes from your own outgoing e-mail account.

## Tell the customer
Each morning the mall gets yesterday's sales for your stores there, one figure per store, from your own e-mail.
