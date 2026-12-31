---
id: claims-file-payers-own-columns
title: A claims file in each payer's own columns
area: till
topic: payment
asks: Each insurer or company wants its claims in its own spreadsheet: its columns, their order, its headings and its way of writing a date
status: ready-with-limits
door: payer
blocked-by: -
recipe: recipes/third_party_payer.md
sample: samples/s43_third_party_payer
request: -
verified: run by kit sample S43 0.9.0 on a test bench of release 27.1.0's code (2026-12-31: a file of five columns in the payer's order, with its headings, a fixed number of the pharmacy's and day-first dates, its amounts to the cent)
related: insurance-co-payment, employer-monthly-allowance, insurer-approval-at-the-till
---
## What you build
Nothing: sample S43 (`samples/s43_third_party_payer`) has it from 0.9.0. On the *Payer*, an administrator adds a row for each column, in the payer's order: what it shows, and the heading the payer wants. One kind of column carries the same text on every row, such as the number the payer knows the pharmacy by. *Dates in the file* sets how a date is written. A payer with no rows gets the standard file.

## Limits
- A CSV with one row for each line of a claim, 300 claims in one file; the next press makes the next file.
- A payer that takes claims through a system of its own, and no file, needs a partner's link.

## Tell the customer
Each insurer gets its claims file the way it asks for it, and your claims clerk presses one button.
