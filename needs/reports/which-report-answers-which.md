---
id: which-report-answers-which
title: Which report that ships answers which question
area: reports
topic: reports-and-bi
asks: Sales by store, best sellers, stock by store, margin by brand, what customers owe, sales per salesperson, profit and loss by store: which reports come with it?
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: sales-and-takings-by-store, report-with-our-own-columns, head-office-bi, report-mailed-on-a-schedule
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); *POS Sale Report* and the profit and loss statement were run on a sandbox on 2026-12-22, the other reports not run
---
## What you build
Nothing to build for these: each is a report that ships. Sales by store and best sellers: *POS Sale Report* (Report Type *Store* or *Item*). Stock by store: *Stock Balance*. Margin by brand: *Gross Profit*, grouped by *Brand*. What customers owe, by customer group: *Accounts Receivable Summary*. Sales per salesperson: *Sales Person-wise Transaction Summary*, or *Sales Person Commission Summary* with commission. Profit and loss by store: *Profit and Loss Statement* by *Cost Center*.

## Limits
- *POS Sale Report* reads the till's own sales. *Gross Profit*, the salesperson summary and the ledger reports read posted invoices: where the company posts each sale as it is made (the default) they show it at once, and where it posts at shift closure, after the day is closed. Never add the two kinds together.
- *POS Sale Report* does not rank: sort its units sold on the screen. Its other limits are on the card *sales-and-takings-by-store*.
- Profit and loss by store needs a cost centre on each store's POS Profile.
- The customer's phone is not a column of *Sales Register*, the list of posted invoices: add it from the report's menu, *Add Column*.
- Each report opens only for someone whose role may read what it lists.
- None ships for: this month against last by store and item group; sell-through as on a past date; members' spend and loyalty points by store; a daily target for each salesperson (targets are monthly); a daily total by tax rate. A saved report (the card *report-with-our-own-columns*) or your BI (the card *head-office-bi*) covers these.
- Any of them can be mailed on a schedule (the card *report-mailed-on-a-schedule*).
- Read in the code of release 26.12.0. *POS Sale Report* and the profit and loss were run on 2026-12-22; the others were not run.

## Tell the customer
The everyday reports come with iVendNext: sales and best sellers by store, stock, margin by brand, what customers owe, sales per salesperson, and profit and loss by store. A few comparisons are saved reports of your own.
