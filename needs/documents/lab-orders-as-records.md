---
id: lab-orders-as-records
title: Lab orders kept as records, with a workflow
area: documents
topic: own-records-and-fields
asks: Optical lab orders tracked in iVendNext, with a job sheet for the lab and the orders to chase
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/optical_prescriptions.md
sample: samples/s42_optical_prescriptions
request: -
verified: read 2026-12-13 · the help site's *What iVendNext offers an optical chain*, the App library's *Optical prescriptions and lab orders* card and the sample's manifest; not run on a site (run on a bench 2026-10-23)
---
## What you build
Our App library app *Optical prescriptions and lab orders*, or your own copy of its sample. A Lab Order is made from the customer's prescription (its lens values copied, read only), with the lab and its reference, the frame, lenses, coatings and tint, fitting heights, the store to collect at and the date due back. Its workflow runs *Send to lab*, *Back from lab*, *Hand over*, *Send back to lab* for a remake, and *Cancel*; a job sheet prints for the lab, and the report *Lab orders to chase* lists the open orders, the one due back first at the top.

## Limits
- The app sends no message: *Ready to collect*, ticked by the workflow and unticked for a remake, lets the retailer's own Notification tell the customer.
- The order shows its prescription's values as they were at its last save.
- Linking a lab order to its till sale needs the optometrist role given Select on POS Invoice.
- Sending the order to the lab's own system is an outside app of yours.

## Tell the customer
Each lab order is tracked from the order to the lab and back until the customer collects it, with a job sheet for the lab and a list of the orders to chase.
