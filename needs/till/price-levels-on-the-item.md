---
id: price-levels-on-the-item
title: Several price levels shown on the item
area: till
topic: till-screen
asks: Show the item's three price levels at the till, so that the salesperson knows how far they can go
status: ready-with-limits
door: field-rules
blocked-by: -
recipe: recipes/field_rules.md
sample: samples/s21_field_rules
request: -
related: minimum-selling-price-approval, discount-above-limit-approval, price-list-for-a-customer-or-group
verified: read 2026-12-24 · the field rules page and the till's code in release 26.12.0 (POS 3.0.0.791); not run on a site
---
## What you build
Up to three text fields on the item, such as *Trade price* and *Lowest price*, and two field rules for each: one shows it in search, one on the basket's line. The rules go on a till theme that the retailer saved. The salesperson then types the price they agreed, where their rights allow it.

## Limits
- The fields show what was typed: they are text, not the price lists' live prices. Whoever changes a price changes the field too, or your service writes it each night.
- Each till theme can show up to three more item fields, of type Data, Select, Int or Check. It cannot show a money field.
- Everyone on that till theme sees them, and so does a customer who can see the screen.
- Showing a level stops nobody from selling below it: that is the card *minimum-selling-price-approval*.

## Tell the customer
The salesperson sees your price levels on the item, as text that you keep up to date. A manager's approval below the lowest price is a separate step.
