---
id: this-weeks-tag-colour-markdown
title: This week's tag colour marked down at the till
area: prices
topic: promotions
asks: Price tags are coloured by the week they went out, and each week one colour is marked down at the till
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: production-station, price-read-from-the-barcode
verified: read 2026-12-18 · the help site's *What iVendNext offers a thrift chain* and *Setting up a thrift store* (the weekly tag color); not run on a site
---
## What you build
A set-up in iVendNext Desk, no app: one item for each category and tag colour (*Men's shirts · Yellow*) with the price in its barcode (the card *price-read-from-the-barcode*), and one promotion for each colour. The promotion has one blank buy row that stands for any basket, lists the colour's items on the get side at a percent off, ticks *Can Repeat In Transaction*, names the thrift stores and runs on the week's dates. Production station prints the tags (the card *production-station*).

## Limits
- Each week a manager dates the next colour's promotion: nothing rotates by itself.
- *Exclude Discounted Items* comes ticked: a line already discounted by hand keeps that discount.
- Without the barcode mask the till charges the item's list price.
- A retired colour's goods still sell at their tag price: staff take them off the shelves.
- Not run, online or offline.

## Tell the customer
Your tags carry the week's colour, and each week the till takes your percent off one colour; a manager dates that colour's promotion in iVendNext Desk.
