---
id: paint-tinting-formulas
title: Each tinted tin's colour and formula kept with the sale, the formula on its label
area: till
topic: questions-during-the-sale
asks: The paint counter keeps each tin's colour and tint formula with the sale, prints the formula on the tin, and charges for the tinting
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: line-detail-for-goods
verified: run on our test bench 2026-12-19 · POS 2.1.0.0 on v16 · a till sale kept both details on the base paint's line and the tinting charge at the price typed over its usual one; the tin label printed the formula; a layout with two details refused; the same code read in release 26.12.0; not run: a label printer
---
## What you build
Nothing to build. Three things in iVendNext Desk:
1. Two line details, *Colour* and *Formula* (Transaction Item Attribute, the card *line-detail-for-goods*).
2. The tinting charge: a non-stock item with its usual price. The cashier changes it with **Open price** on the line.
3. The tin label: a Retail Label Layout that prints `{detail.Formula}` beside the item's name. Cashiers print labels when their Retail Permission has *Print Labels* (on by default).

At the counter the cashier rings the base paint, opens **Item details** on its line and types the colour and formula, rings the tinting charge, then **Print label** on the base paint's line.

## Limits
- Nothing finds a customer's earlier formula at the till: the customer brings the old tin or receipt, or the tinting machine's own software keeps formulas per customer, as most do.
- A label prints one line detail, so the formula: the colour stays on the sale.
- A line detail is optional, and offline the till does not ask for it.
- The formula prints as text. A layout that prints a barcode needs the item's own barcode. Labels need a connection.
- The cashier's price stays within the price limits of their Retail Permission around the usual price; a manager approves one beyond them.
- The formula is not sent to the tinting machine.

## Tell the customer
Each tinted tin's colour and formula stay with the sale, the formula prints on the tin's label, and the tinting is charged at the price the counter sets.
