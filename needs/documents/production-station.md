---
id: production-station
title: Production station
area: documents
topic: own-records-and-fields
asks: A processing room's station that prints a priced tag in the week's colour with one tap, counts each worker's tags, and sends full carts into stock and on to stores; a bakery, deli or butchery that records what it made, wasted and cut
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/production_station.md
sample: samples/s64_production_station
request: -
verified: run on a bench 2026-12-30 · S64 0.7.2's plan and requisition after two shut Fridays, for a sister store, a new store and a day with a delivery alone, a batch with an ingredient that is not stocked, and the 37 kinds of sale, order and delivery again, against figures worked by hand (341 laptop tests, 239 canaries); run on a bench 2026-12-24 · S64 0.6.1's plan and requisition for 37 kinds of sale, order and delivery against figures worked by hand, among 12,597, 112,597 and 1,012,597 till sales, and the update from the listed 1.5.0; run on a bench 2026-12-23 · S64 0.6.0's plan and requisition for 31 kinds of sale, order and delivery, by the till, in Desk and as a Handheld bills it, against figures worked by hand, on the listed 1.4.0, on the new service before the update and after it; run on a bench 2026-12-21 · S64 0.5.0's fresh counter: the plan and the requisition for each kind of till sale, order, hand-over and return against figures worked by hand, a carcass's cuts, goods made before the requisition is raised, and the update from the listed 1.3.0 (209 laptop tests, 139 canaries); run on a bench 2026-12-15 · S64 0.3.0's station (the worker's count today, a middle tag taken back and its cart's receipt and transfer, the cart's slip) through the update from the listed 1.1.0 (191 laptop tests, 114 canaries); read 2026-12-13 · the help site's *What iVendNext offers a thrift chain* and *a grocery chain*, the App library's Production station card (1.1.0) and kit sample S64 0.2.0, for the fresh counters (not run on a site); run on a bench 2026-11-28 · the tagging (tags at two colours, one hundred printed in a row through the browser's print to PDF, decoded and scanned at the till; carts received at no value and moved to a store; the counts and sell-through)
---
## What you build
The App library's Production station answers it as listed; sample S64 is the same app to copy and change. A station screen opened by a link on the station's own browser, with no sign-in.

**Tagging:** a worker taps their name, a category and one of its prices, and a tag prints whose barcode carries the price, in the colour the rotation gives today. *Send cart* posts the cart into the processing room at no value and moves it to a store, each once, and prints the cart's slip. The worker sees her own tags today beside her name and takes back any tag of the cart before it is sent. A Desk report counts pieces by day, station and worker, and sell-through by colour week.

**A fresh counter:** *Made* posts a batch from the item's default recipe at its ingredients' cost; *Wasted* takes stock out with the reason the retailer named; *Cut* breaks a carcass into cuts that add up to its cost. The section head's production day plans from what left the counter's store on the last four same weekdays the store was open (a day it was shut is passed over; a customer's order counts when it is handed over at the till, or delivered by the back office or a Handheld) and raises the requisition from the main store.

## Limits
- The station prints through the browser's own print: set Chrome or Edge to print without asking (`--kiosk-printing`) and the tag's size in the label printer's driver, then print one tag, or post one batch, on the chain's own printer and stock before the first shift.
- A price is one of the prices the settings list for its category: one-off pieces are priced in the store.
- A cart holds at most 5,000 tags; a report covers at most 92 days. Sold counts every unit of a colour's items in the week's window.
- A fresh counter needs a default recipe (BOM) on each item it makes, a carcass recipe with each cut's share (on today's engine each cut needs a selling price on the default price list instead), and each waste reason as a Stock Entry Type with the purpose Material Issue. The plan holds no order still waiting, none delivered by a Sales Invoice with *Update Stock* and no order typed in Desk that no till took; goods the till handed over and the back office took back stay counted.
- A site whose labels do not carry the price their scan reads back (before the engine's label fix of 12 October 2026, in every iVendNext release from 26.12.0) refuses the prices it cannot carry, and says so.
- The service runs on CitiXsys hosting in the United States; the only thing it reads of a customer is the name on a delivery note made from an invoice, to find the till sale it delivers.
- Not in the app, so each is a version of your own: a condition or grade on each piece, more than one level of category, raw printer commands through an agent on each station.

## Tell the customer
Each worker prints a priced tag in this week's colour with one tap, and a full cart reaches the store's stock in one more; a fresh counter records what it made, wasted and cut, and the section head plans the day and orders from the main store.
