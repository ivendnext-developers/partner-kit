---
id: note-on-a-sale-line
title: A note on a sale line, on the receipt and the kitchen ticket
area: till
topic: questions-during-the-sale
asks: The cashier adds a note to a line, such as "no onions", and it reaches the receipt and the kitchen
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: send-to-the-kitchen-by-course-and-station, kitchen-screen-reads-station-tickets, line-detail-for-goods
verified: read 2026-12-13 · the help site's *Editing the Basket* and *What iVendNext offers a restaurant*, and the till's line, receipt and kitchen code in the December release; not run on a site
---
## What you build
Nothing to build: the note in the till's line editor, up to 140 characters, kept on the sale line. The till's own receipt prints it under the item, and the kitchen ticket prints it under the dish, at the station's printer and on its kitchen screen (the card *send-to-the-kitchen-by-course-and-station*).

## Limits
- A receipt layout of your own, named on the POS Profile, prints the note only if it prints the line's description.
- The kitchen gets the note the line had when it was sent: a note added or changed after *Send* is not sent again.
- When a held sale is resumed, two lines of one item at one price become one line, with the first line's note.
- Offline the line editor has no note field; a note typed before the connection dropped is kept. Not run.
- A note is free text: for a set choice per dish, use the dish's options (the card *dish-choices-and-options*).
- Not run on a site.

## Tell the customer
The cashier adds a short note to any line, such as "no onions"; it prints under the item on the till's receipt and under the dish on the kitchen ticket.
