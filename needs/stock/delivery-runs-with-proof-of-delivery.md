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
related: shipments-and-delivery-trips
verified: 2026-12-16 · laptop (30 tests) · our test bench, v16 (a van, two drivers as Limited users, three delivery notes on two trips: each driver landed on /delivery, never opened the Desk and saw only their own stops; Delivered with a signature and a photo, Refused in part and Not delivered kept as proofs read only by the planner, under each delivery note and trip; Booked back by the planner)
---
## What you build
A page for drivers, who open it on their own phones at `/delivery` and never the Desk, listing their own trips of today from iVendNext's *Delivery Trip* (its vehicle, driver and delivery notes as stops, in order), and a *Proof* record per stop, your manifest's own: Delivered or Refused in part with who took the goods and a signature or photo kept as private files (and, for a refusal, the lines that came back), or Not delivered. Each proof carries the delivery note's store, so a planner limited to a store sees only its proofs. A workflow takes the proofs with goods back to *Booked back*; only the planner's role reads them, under each delivery note and trip.

## Limits
- From release 27.1.0 drivers open `/delivery` with a Limited user. On 26.12.0 each driver needs a Desk user, and opens the page from Desk.
- The app books no return: the store books it from the delivery note.
- No route planning, map or message to the customer.
- Delivery slots at the sale come later.

## Tell the customer
Every delivery has proof of who took it, signed or photographed at the door, kept with the delivery note for the people who run deliveries, and anything that came back is listed until the store books it. On release 26.12.0 each driver needs a Desk user.
