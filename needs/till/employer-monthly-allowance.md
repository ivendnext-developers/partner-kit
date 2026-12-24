---
id: employer-monthly-allowance
title: Staff purchases the employer pays for, up to a sum each month
area: till
topic: payment
asks: Staff buy against a monthly limit; the employer pays up to an allowance and the person pays the rest
status: ready-with-limits
door: payer
blocked-by: -
recipe: recipes/third_party_payer.md
sample: samples/s43_third_party_payer
request: -
verified: VERIFIED_LINE
related: insurance-co-payment, staff-discount-monthly-allowance, account-customers-and-credit-limits
---
## What you build
A payer service, from sample S43 (`samples/s43_third_party_payer`). The employer is a *Payer*, with a *Plan* that carries a *Monthly allowance per customer*; each staff member is a *Member*, with a customer record of their own. The cashier puts the person's customer record on the sale and presses **Payer**: the employer's share is what the plan pays, up to what is left of the person's month, and the person pays the rest with the till's own tenders. The employer's share is owed by the employer's own customer record and goes in the claims file. A retailer that simply gives its staff a benefit, which nobody pays back, needs no app: use the staff discount's monthly allowance.

## Limits
- **Online only,** as every payer sale is.
- The month is the calendar month, and nothing carries over. The return of last month's sale gives nothing to this month.
- One customer record is one allowance, at all stores and over all the employer's plans.
- With nothing left the till says so. On a sale that takes the last of it, the till shows the smaller share and not the reason.
- Two sales open at the same time for one person can together go over the allowance; the next press counts both.
- No allowance per day, per shift or per year.

## Tell the customer
Your staff buy at the till, their employer pays up to a sum each month, and each person pays the rest on the same sale.
