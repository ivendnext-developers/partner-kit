---
id: shipments-and-delivery-trips
title: Shipments with the carrier's tracking number, and one vehicle's deliveries as a trip
area: stock
topic: moves-and-orders
asks: Record each shipment with its carrier and tracking number, and plan a van's deliveries as one trip
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/04_configure_first.md
sample: none
request: -
related: pick-pack-deliver-on-handheld
verified: read 2026-12-13 · the help site's *What iVendNext offers a distributor*, *Shipment* and *Delivery Trip*, and Desk's and the engine's code in the December release; not run on a site
---
## What you build
Records in iVendNext Desk. A Shipment for each delivery, made from its delivery notes, with the parcels (measured in the company's own units), the carrier, the service and the tracking number. A Delivery Trip for one vehicle and driver, with a stop for each submitted delivery note, the Handheld's deliveries included.

## Limits
- No carrier is connected: the carrier, the tracking number and the tracking status are typed in by hand, and no label or booking is made.
- A trip is submitted only with an active driver whose licence is valid on the departure date, and a delivery note sits on one trip at a time (read from the code).
- Working out the route and the arrival times needs a Google Maps key in Desk's Google Settings; e-mailing customers that their goods are on the way needs a dispatch e-mail template in Delivery Settings and the site's outgoing e-mail (read, not run).
- Not run on a site.

## Tell the customer
Each shipment is recorded in iVendNext Desk with its parcels, carrier and tracking number, and a van's deliveries are planned as one delivery trip with a stop per customer.
