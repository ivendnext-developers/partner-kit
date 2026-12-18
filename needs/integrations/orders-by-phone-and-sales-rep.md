---
id: orders-by-phone-and-sales-rep
title: Orders by phone and on customer visits, as quotations and sales orders
area: integrations
topic: online-shops-and-orders
asks: Our order desk takes orders by phone and our representatives on customer visits; each is quoted, then becomes an order that is picked, delivered and invoiced
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: call-centre-orders-by-district, quote-at-the-till, pick-pack-deliver-on-handheld, account-customers-and-credit-limits
verified: read 2026-12-18 · the help site's *What iVendNext offers a distributor*, and release 26.12.0's Selling workspace and starter profiles; not run on a site
---
## What you build
Nothing to build: the Selling workspace in iVendNext Desk. The clerk or representative makes a Quotation for the customer and turns it into a Sales Order when the customer says yes; an order can also start with no quotation. It is picked and delivered from Desk or on iVendNext Handheld (the card *pick-pack-deliver-on-handheld*) and invoiced on the customer's payment terms.

## Limits
- Each clerk or representative is a Desk user with the Sales User role: no starter profile carries it, so add it to the person.
- A Desk quotation is not the till's quote: the till lists only the quotes it saved (the card *quote-at-the-till*).
- An order ships from the warehouse it names; to send it to the store of the customer's district, add Call-centre orders by district (the card *call-centre-orders-by-district*).
- Credit limits: the card *account-customers-and-credit-limits*.
- Not run.

## Tell the customer
Your order desk and representatives quote by phone or on a visit, turn the quote into an order, and the warehouse picks, delivers and invoices it in iVendNext Desk.
