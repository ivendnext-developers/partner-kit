---
id: reason-codes
title: A coded reason for a void, a return or a discount
area: till
topic: cash-voids-returns
asks: A coded reason required when a cashier voids, returns or discounts
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/configure_no_code.md
sample: samples/s5_config_pack
request: -
verified: run on a sandbox 2026-12-13 · POS 2.1.0.749 · a Sale Discount reason with *Comment Required* saved and listed among the active reasons of its type, one with no description refused, then deleted; the Retail Setting switches read; not run: the till asking for a reason, a sale keeping it
---
## What you build
Reason Code Master rows (a description, a type, *Is Active*, and *Comment Required* for a note) and, on Retail Setting's *Reason Code Required* tab, the switch for each type: void, suspend, cash in and out, sale and item return, sale and item discount, price override. A void reason also needs *Save Voided Transaction*; the kept voided sales are then a list in iVendNext Desk: *POS Invoice* filtered on *Void Transaction* is *Yes*, each a draft with its reason (read in release 26.12.0's code on 2026-12-27, not run).

## Limits
- With a switch on, the till asks; for a void, a return, a held sale and cash in or out its server also refuses one with no reason. A discount or price override with no reason still books, and a sale entered in Desk or over the API is never refused for one.
- A type with no active reasons: the cashier types one (a void offers a short built-in list). A line void uses the *Void Sale* reasons.
- Offline, voids and returns are refused; a discount's reason taken offline is kept when the sale posts.

## Tell the customer
The till asks the cashier for a coded reason, with a note where you require one, on each void, return, hold, cash movement and discount you switch on, and keeps it on the sale.
