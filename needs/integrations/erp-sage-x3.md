---
id: erp-sage-x3
title: An ERP on Sage X3
area: integrations
topic: erp
asks: Our Sage X3 keeps the books and master data: items, prices, customers, suppliers and purchase orders come from it, and the stores' sales, payments, returns, orders and stock moves go back
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_sage_x3 = Sage X3
verified: read 2026-12-25 · the help site's *Which systems connect today* (*Available* since 25 Dec), its Sage X3 page and the App library's Sage X3 card (3.0.0); not run on a site
---
## What you build
Our Sage X3 connector, an App library app sold by key, which you or we add to the site. It brings items, units, product groups, prices, tax rates, surcharges, customers with their addresses and groups, suppliers, sites as warehouses, currencies, exchange rates, payment methods, purchase orders and the stock movements made in Sage X3. It sends sales invoices with their payments, returns, store orders with their first advance, deliveries, goods received against a purchase order, stock receipts and issues, transfers, and customers made in iVendNext. Each kind of record it sends has its own switch, off until the customer ticks it. Its records show on the Integrations Hub.

## Limits
- Ask us which build the customer's site runs before you quote it: each connector is proved against the customer's own system before it goes live.
- We set up our own read views on the customer's Sage X3 before the first load. Before payments are sent, the customer's Sage X3 team adds an index to the live folder so that Sage X3 refuses the same payment twice.
- An order with a discount or a charge is not sent, so its delivery and invoice wait too. Only the first advance on an order is sent, and a canceled order is canceled in Sage X3 by hand.
- When a return pays back cash or card, the credit memo crosses and the payment does not. A payment on account crosses when one payment method pays one invoice.
- Till closings, the till's over or short, store expenses and stock counts stay in iVendNext.
- Stock receipts, issues, transfers and order deliveries with serial or batch numbers are not sent (goods received against a purchase order are), nor is a transfer of more than 10 lines.
- Where Sage X3 prices by quantity, the price for the smallest quantity is the price.
- One connection serves one Sage X3 folder and company code.
- Nothing before the go-live times set on the connection is sent.

## Tell the customer
Our connector keeps your Sage X3 as the books and master data: items, prices, customers, suppliers and purchase orders come from it, and your stores' sales, payments, returns, orders and stock moves go back to it.
