---
id: blind-counts
title: Blind till counts for cashiers
area: till
topic: cash-voids-returns
asks: Cashiers count the drawer without seeing what the till expects
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's close and the engine's POS Shift Profile in the December release; not run on a site
---
## What you build
A setting in iVendNext Desk: untick *Show System Count* on the POS Shift Profile the cashier counts under (named on the cashier's user, or the team's). The till's close then asks for the count and never shows the expected figure or the difference, even after the count is saved.

## Limits
- The default profile shows the expected figure: make a blind profile and give it to the cashiers.
- The X report shows a blind cashier no expected cash for their own register either.
- A cashier whose user names no shift profile cannot finish a close: give every cashier one.
- Not run on a site.

## Tell the customer
Cashiers count the drawer at the close without seeing the expected figure.
