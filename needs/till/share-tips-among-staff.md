---
id: share-tips-among-staff
title: Tips shared among the staff, by hours or by role
area: till
topic: payment
asks: Tips are pooled for the week and shared by hours worked, or tipped out to the bar and the kitchen, and a manager approves the sheet before payroll pays
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/tip_sharing.md
sample: samples/s83_tip_sharing
request: -
related: tips-at-pay, staff-clock-in-at-till
verified: 2026-12-24 · laptop (65 tests, 50 of 50 canaries RED) · our test bench, v16 (tips taken at the till by four people, shifts, both ways of sharing, sent, rejected, approved, a closing cancelled, a shift with no store; the workflow with a step of the retailer's own before and after the approval; 50 stores and a million till sales in one pass of 20 seconds)
---
## What you build
Your manifest adds a *Tip rule* for each store (by hours, or a percent for each role) and a *Tip sheet* for each store and week. Your service works the sheet out every hour from the till's tip journals and the time clock. The store manager presses one button, which works the shares out again and sends the sheet only when no amount moved; an approver says yes in a workflow; payroll reads the approved sheets.

## Limits
- It books nothing and pays nobody: the payout is the accountant's and payroll's.
- Only tips taken at Pay count. A tip written on a card slip afterwards is added by hand.
- Everyone who shares by hours must clock in at a till, the kitchen too.

## Tell the customer
Each week's tips are shared among your staff by hours worked, or tipped out by role, and nobody is paid before a manager has approved the sheet.
