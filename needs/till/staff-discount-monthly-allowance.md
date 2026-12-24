---
id: staff-discount-monthly-allowance
title: A staff discount with a monthly allowance
area: till
topic: limits-on-a-sale
asks: Staff buy at the till at a staff rate, and each may take only so much discount a month
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791); not run on a site
related: manager-approval-cap-per-day, coupon-or-loyalty-cap, employer-monthly-allowance
---
## What you build
Settings in iVendNext Desk, no app. In **Retail Setting**: *Employee Discount (%)*, the staff rate, and *Employee Monthly Allowance*, the most discount each staff member may take in a month (0 turns the limit off). On each staff member's own customer record tick *Is Staff (POS Employee Discount)* and fill their *Staff ID*. Tick *Excluded From Staff Rate* on an item group that never takes it. Tick *May Apply Employee Discount* on the Retail Permission of the cashiers who may apply it. At the till the cashier attaches the staff member's customer record and applies the staff rate; the till shows what is left of the month.

## Limits
- The rate and the allowance can be set for one person (*Staff Discount (%)*, *Staff Monthly Allowance* on their customer record), for a grade (the same two on their customer group) or for everyone; the nearest one set wins. 0 on a person or a grade means *not set*, not *none*.
- Past the allowance the staff rate stops: the rest of the sale is at full price, and the line where it runs out takes part of it. The allowance never refuses the sale.
- A staff rate above *Cumulative Discount Threshold (%)* (15% unless changed) needs a manager on each sale: raise the threshold, or untick *Staff Discount Counts Toward Threshold*, both in Retail Setting.
- The staff rate never stacks on a line a promotion or a markdown already prices lower, and never applies to a gift card. A price the cashier types below the list takes the staff rate off that price.
- The month is the calendar month. It counts the staff rate given on booked till sales: a cancelled sale gives it back, a return does not, and a parked sale counts once it is paid.

## Tell the customer
Your staff buy at the till at their staff rate until their monthly allowance is spent; after that they pay full price, and the till shows what is left.
