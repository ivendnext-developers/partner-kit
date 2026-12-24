---
id: fee-or-surcharge
title: A fee or surcharge added to a sale
area: prices
topic: fees-and-add-ons
asks: A surcharge or fee added to the sale: on an item, a service charge, a delivery or card fee
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release (the till's surcharge pass, the service mode, the engine's Surcharge); not run on a site
related: call-centre-orders-by-district
---
## What you build
A setting in iVendNext Desk: a Surcharge, with the company's Surcharge Accounts row. An item that carries a default surcharge (*Has Default Surcharges* on the item) adds it to every sale of that item; a service mode's service charge is added to every sale in that mode; and the cashier can add a surcharge to one line or to the whole sale. The till books it on the server, the same as Desk.

## Limits
- No charge follows the payment method by itself: a card fee is a surcharge the cashier adds.
- An item's own surcharge is worked out offline too; one the cashier adds needs a connection.
- Taking a service mode's service charge off needs its own right, or a manager.
- Without the company's Surcharge Accounts row the sale carrying the surcharge is refused (read in the engine's code, not run).
- A surcharge marked non-refundable stays when the sale is returned.
- Not run on a site.

## Tell the customer
Fees and service charges are set up once and added to the sale by the till, from the item, the service mode or the cashier; a card fee is one the cashier adds.
