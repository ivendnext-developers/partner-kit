---
id: report-mailed-on-a-schedule
title: A report mailed by itself every morning
area: reports
topic: scheduled-jobs
asks: Send the sales report to the area managers every morning as a spreadsheet
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: nightly-job, which-report-answers-which, debtors-statement
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): *POS Sale Report* by store made as Excel, CSV, PDF and in the message, with yesterday's and today's sales, and put in the outgoing mail by *Send Now*
---
## What you build
Nothing to build: an *Auto Email Report* in iVendNext Desk. Choose the report and its filters, the people, the format (Excel, CSV, PDF or in the message) and how often: every day, on weekdays, weekly or monthly.

## Limits
- A System Manager or Report Manager sets it up. It shows what the user it names may see.
- No hour can be chosen: it goes out with the night's jobs.
- Set the from-date field, the to-date field and the period, or every mail repeats the same dates. A daily period covers yesterday and today.
- A list report sends 100 rows as it comes: raise *No of Rows*.
- Each user can have up to twenty of these as shipped; System Settings raises that.
- The site needs its outgoing e-mail set up.
- A nightly job that does more than mail a report is the card *nightly-job*.
- The night's job and the mail's arrival were not seen (the sandbox sends no mail): send it once by hand first.

## Tell the customer
The reports you choose are mailed by themselves to the people you name, daily, on weekdays, weekly or monthly, as Excel, CSV or PDF.
