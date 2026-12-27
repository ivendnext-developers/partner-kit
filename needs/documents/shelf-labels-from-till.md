---
id: shelf-labels-from-till
title: Shelf and item labels printed from the till
area: documents
topic: layouts-and-labels
asks: Print shelf labels from the till
status: ready-with-limits
door: label-layout
blocked-by: -
recipe: contracts/pages/label_layout.md
sample: none
request: -
verified: read 2026-12-14 · the label layout page at POS build 2.1.0.801 and guide chapter 12; not run on a site · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
A label layout the retailer declares or your manifest installs (HTML, or Zebra printer commands); the till prints it from an item's card or a basket line, on any printer the device reaches, or on a network label printer its till names. From release 27.1.0 a layout can be a shelf talker: the promotion's price, the regular price, its end date and its words. From POS version 2.1.0 it may print up to three of the item's own fields, `{item.<fieldname>}` (a strength, a route, an allergen list), and one detail typed on the basket line, `{detail.<attribute>}` (a dispensing label's dose): the label layout page.

## Limits
- Labels from the back office and from Handheld print through a desktop utility. The store's name (`{store}`) prints on labels from the till only; the back office's labels carry the item's fields.
- At most three item fields, each a Data, Select, Int or Check field every role reads (never a money field), and one line detail; a fourth field, a second detail or a field only some roles read is refused when the layout is saved.
- A field changed or limited to some roles after the layout was saved prints nothing in its place; a line detail prints nothing on a label from the item's card or when the line has none typed.
- A talker fills only for a promotion that prices one unit down at the cashier's store today (not *3 for 10*, not one off the whole sale); its *was* price is today's list price, not a 30-day lowest. Keep a talker layout for promoted items and the shelf label for the rest; not run.

## Tell the customer
Stores print labels from the till; the back office uses the desktop utility.
