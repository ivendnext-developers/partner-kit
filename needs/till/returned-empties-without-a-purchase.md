---
id: returned-empties-without-a-purchase
title: The deposit on bottles and cylinders, charged at the sale and refunded for empties
area: till
topic: cash-voids-returns
asks: A deposit added to the sale for each bottle or gas cylinder, and empties handed back at the till for their deposit, without a new purchase
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-14 · the help site's *What iVendNext offers a liquor chain* and *Surcharge*, the till's and the engine's code in the December release, and *What's new* for build 2.1.0.791; not run on a site · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
The deposit on the sale: a Surcharge in iVendNext Desk, a flat amount marked *Refundable*, listed on the item's Surcharge List as type *Sale*. The till adds it to the line for each unit sold.

Empties handed back on their own: a container item marked Returnable in iVendNext Desk, priced at the deposit; at the till, *Return items without the sale* refunds it.

## Limits
- A return with the receipt gives the refundable deposit back with the goods (read from the code, not run).
- The Surcharge needs its account row for the company, or the sale is refused; offline the till adds the item's deposit too (read from the code, not run).
- Whether the deposit is taxed: not run.
- An empty refunded without the sale is not matched to the sale that charged its deposit.
- A refund without the sale needs a manager's approval, unless the cashier holds the *refund without a receipt* right; it is not offline.
- From release 27.1.0 an item ticked *Returnable container* in iVendNext Desk (a catalog sync may set it) is taken back at the till without a manager; not run.

## Tell the customer
The deposit is added to the sale for each bottle or cylinder and given back on a return with the receipt; empties brought back on their own are refunded at the till, with a manager's approval or by cashiers given that right.
