---
id: dishes-taken-off-after-sending
title: Which dishes were taken off after the kitchen had them
area: reports
topic: reports-and-bi
asks: Which dishes came back or were taken off after they were sent to the kitchen, and from which station
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/04_configure_first.md
sample: none
request: -
app: ivendnext_ksc = Kitchen screen
verified: 2026-12-24 · our test bench · the report view of Retail Kitchen Order as a Retail Manager, over dishes taken off a table's check and off a counter sale at the till
related: kitchen-times-by-station, manager-approvals-kept
---
## What you build
A saved report in iVendNext Desk, with no app: open *Retail Kitchen Order* in the report view, add the order's *Register* and, from its lines, *Item Name*, *Quantity*, *Station* and *Sent At*, filter the lines by *Kind* equals *Void*, and save it. A Retail Manager can do it.

## Limits
- It gives the dish, the quantity, the station and the time, and it leaves out the dishes given free. The App library's Kitchen screen lists both kinds each morning, with the reason typed for a free one.
- The till asks for no reason when a dish is taken off, so no list can give one.
- A dish taken off is not always bad cooking: a mistake at the till is on the list too.
- Who allowed each one is in the approvals list (the card *manager-approvals-kept*).

## Tell the customer
You can list today the dishes that were taken off after the kitchen had them, by station and time, in a report you save once.
