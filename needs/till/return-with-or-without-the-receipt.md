---
id: return-with-or-without-the-receipt
title: A return with the receipt, without it, or with no sale to find
area: till
topic: cash-voids-returns
asks: Take a return against the receipt, or without one with a manager's approval
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: exchange-in-one-visit, refund-to-store-credit, refund-by-the-sales-own-methods, reason-codes
verified: read 2026-12-18 · release 26.12.0's notes and the till's changelog at its tag; not run on a site
---
## What you build
Nothing to build: the till's own returns. With the receipt, the cashier scans or types the sale number, picks the lines and quantities, and pays the refund back. Without the receipt, the cashier finds the customer's sale by name, phone or the card's last four digits. An item brought back with no sale to find is the till's item return. Each needs its own right on the cashier's Retail Permission, or a manager's approval.

## Limits
- The receipted return needs the sale return right; the no-receipt return its own higher right or a manager's approval, used once; the item return the item return right.
- A return opens with nothing ticked, and *Pick every item* returns the whole sale; a sale can be found by its serial or lot (release 26.12.0).
- A no-receipt refund is always paid at a register with a drawer, never on a phone.
- A blocked refund says who can fix it, and a card-machine payment is turned away on the refund chooser with what to do instead.
- Lines the till will not take back say why: a gift card or coupon line, an item not *Returnable*, a return window passed, already returned, an item sold on a promotion unless Retail Setting's *Refund for promotional Items* is ticked (the card *returnable-days-and-final-sale*).
- A reason is asked where the store asks for one, from its own return reasons.
- A return needs a connection. Not run on a site.

## Tell the customer
Customers return with their receipt at any till of the store; without it, a manager approves and the refund is paid at a register.
