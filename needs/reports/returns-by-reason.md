---
id: returns-by-reason
title: Returns counted by reason across stores
area: reports
topic: reports-and-bi
asks: Report our returns by reason, store by store, to see what comes back and why
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: reason-codes, return-disposition
verified: run on our test bench 2026-12-16 · POS 2.1.0.0 on v16 · three till returns with their reasons (Damaged twice, Wrong size once), one of whose sales also had a discount reason; the saved report, run as a Retail Manager, counted them by reason and left the copied discount reason out
---
## What you build
Nothing to build. Two steps in Desk:
1. The reasons: Reason Code Master rows of type *Sale Return* (Damaged, Wrong size and so on), and on Retail Setting the reason for **Sale Return** ticked, so the till asks one on every return (the card *reason-codes*).
2. The report: in the POS Invoice list, filter *Is Return (Credit Note)* = Yes and the *Reasons Code* table's *Reason Type* = Sale Return, add its *Reason Code* column, group by *Reason Code* with the count, and save the report view (**Save As**). Filter by *POS Profile* for one store.

## Limits
- One reason per return, for the whole return: a return of several items counts once under its reason, and the reason does not say which item it was for. Items by reason in one table is not configuration.
- A return copies its sale's reasons too (a discount's, a price override's): the *Reason Type* filter keeps them out.
- Returns made before the setting was on carry no reason.
- Whoever opens it needs a role that reads POS Invoice (Retail Manager does).

## Tell the customer
Every return at the till carries a coded reason, and the head office counts returns by reason from one saved report, for all stores or one at a time.
