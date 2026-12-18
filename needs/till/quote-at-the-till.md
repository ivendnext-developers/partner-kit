---
id: quote-at-the-till
title: A quote saved at the till and turned into a sale later
area: till
topic: till-screen
asks: Give the customer a quote at the till and turn it into a sale or an order when they come back
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-18 · the till's quotation code in release 26.12.0 and the help site's quotations page; not run on a site
---
## What you build
Quotes at the till: the cashier saves the basket as a quote, valid for Retail Setting's *Quotation Validity in Days*, finds it later, edits it, and turns it into a sale or an order. A sale from a quote takes all its lines or some; lines already sold are named back, so no line is sold twice.

## Limits
- Needs the cashier's *Quotation* right and a connection; a quote belongs to its store.
- It holds the quoted list prices while valid; promotions are applied again when it is turned into a sale, and an edited quote is priced at today's prices.
- An expired quote is turned into a sale only with *Allow Conversion of Expired Quotation* on and the user's *Convert Expired Quotation* right.
- No gift cards, coupons or pickup and delivery lines on a quote.
- When some lines of a quote are sold, a dish goes with all its options and a cross-sell offer with its qualifying item.
- A quote books no stock and no money until it is turned into a sale.

## Tell the customer
Cashiers give quotes at the till and turn them into sales when the customer returns.
