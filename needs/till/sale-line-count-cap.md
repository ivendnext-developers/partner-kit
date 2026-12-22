---
id: sale-line-count-cap
title: A limit on the number of lines in one sale
area: till
topic: limits-on-a-sale
asks: No more than a set number of lines on one sale
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: line-quantity-cap
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791) through the till's own calls: with the limit at 2, a sale of 3 lines was refused at payment in the till's words; the refusal as the line is added was read in the till's code
answer: standard
---
## What you build
A setting in iVendNext Desk: *Most Lines on One Sale* in Retail Setting. The till refuses the line that would go over it, as the cashier adds it, and no sale over it can be paid. 0 or blank means no limit.

## Limits
- One number for every store.
- It counts the lines the cashier sees; the receipt can print more (a promotion that splits a line, or a line taken from several lots). For a printer's or a fiscal device's limit, set it a few lines lower.
- An order's change is judged too; a restaurant's open check is judged only when it is paid.
- A till reads a changed limit when it next starts a sale; a sale made offline before that is not refused when it arrives.
- Our Till guard rules app has the same rule at Pay, for a store that already uses it: set one of the two.

## Tell the customer
The till stops the line that would take a sale over your limit and tells the cashier to ring the rest as another sale.
