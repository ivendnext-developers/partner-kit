---
id: delivery-runs-with-proof-of-delivery
title: Each driver's stops on a phone, with a signature or photo at the door and what came back
area: stock
topic: moves-and-orders
asks: The store's own delivery runs on the driver's phone, stop by stop, with proof of delivery (who took it, a signature or a photo) and the goods refused or not delivered recorded for the store to book back
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/deliveries.md
sample: samples/s76_deliveries
request: -
verified: pending
---
## What you build
A Desk page for drivers listing their own trips of today from iVendNext's *Delivery Trip* (its vehicle, driver and delivery notes as stops, in order), and a *Proof* record per stop, your manifest's own: Delivered with who took it and a signature or photo kept as private files, Refused in part with the lines that came back, or Not delivered. A workflow takes the proofs with goods back to *Booked back*; only the planner's role reads them, under each delivery note and trip.

## Limits
- The app books no return: the store books it from the delivery note.
- No route planning, map or message to the customer.
- Delivery slots at the sale come later.

## Tell the customer
Every delivery has proof of who took it, signed or photographed at the door, kept with the delivery note for the people who run deliveries, and anything that came back is listed until the store books it.
