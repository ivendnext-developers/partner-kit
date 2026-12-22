---
id: sales-and-takings-by-store
title: Sales by store and item, and takings by payment method
area: reports
topic: reports-and-bi
asks: A daily sales report by store: what each store sold, and what each store and cashier took by each payment method, for any dates
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: daily-flash-report, run-a-shop-report, sales-by-item-server-day-part
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791): for a day of four sales, *Tender Collection Report* gave 42.13 in cash by store, by cashier and sale by sale, the four bills to the cent (a round-up of 0.11 is not in it), and *POS Sale Report* the four units at 40.00 before tax with 2.67 of tax; the limits below were read in the reports' code
answer: standard
---
## What you build
Two reports that ship in iVendNext Desk. *POS Sale Report* gives sales, refunds, net sales, tax and units for a period, by item, item group, customer or customer group, for each store and POS Profile. *Tender Collection Report* gives what was taken and paid back by each payment method, by store, POS Profile, cashier or single sale. Accounts Manager, Accounts User and Retail Manager can open them.

## Limits
- On release 26.12.0 do not use the *Discount* column of *POS Sale Report*: it counts a discount on the whole sale once for every line, and a line's discount for one unit only.
- *Net Sales* adds up the lines after their own discounts and does not take off a discount given on the whole sale. Where your prices include tax it includes the tax, so it will not equal the day's close: use the close for sales before tax.
- On release 26.12.0 both reports show every store to anyone who may open them, whatever stores the user is limited to.
- *POS Sale Report* reads orders as well as sales, so goods ordered and later handed over appear at both steps. Do not use it for a store that takes orders.
- *Tender Collection Report* lists On Account and Loyalty Points beside the money: leave both out for what was taken. A sale on account shows when it is sold, and again when the account is paid.
- Tips and round-ups are not in *Tender Collection Report*: add them before you match it to the drawer or the card machine.
- Tills that share a POS Profile show as one, *POS Sale Report* has no cashier, and gift cards sold are kept out of its sales, in a column of their own.
- In *Tender Collection Report* by single sale, two payments of the same amount by the same method on one sale show as one line; use it by store or by POS Profile for totals.
- Both read what the tills have sent: a sale made offline appears once its till is back online.

## Tell the customer
iVendNext Desk reports sales by store and item, and takings by payment method, for any dates. Item sales are shown before whole-sale discounts and are not reliable for stores that take orders. On release 26.12.0, anyone who can open these reports sees every store.
