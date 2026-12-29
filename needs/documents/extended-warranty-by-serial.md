---
id: extended-warranty-by-serial
title: Extended warranties kept against the unit they cover
area: documents
topic: own-records-and-fields
asks: Track each extended warranty by the unit's serial number, with its dates; tell a customer whether a unit is still covered; a warranty that follows a return or an exchange; a warranty certificate
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/extended_warranties.md
sample: samples/s100_extended_warranties
request: -
related: extended-warranty-as-item, warranty-check-at-till
verified: 2026-12-29 · our test bench, v16, and a demo site on release 26.12.0
---
## What you build
Two fields on the plan's item (its months, and whether it counts from the sale day or from the end of the maker's warranty) and a service that looks every 5 minutes. The booked sale says which unit each plan was sold with, so nobody types a serial number at the till. Each plan gets a record with its unit, dates, customer and sale. It ends when the plan comes back, and moves to the new unit on an exchange. *Extended warranties*, free in the App library, is this sample.

## Limits
- The plan is sold as an item option or a cross-sell offer of the product. One rung up by itself, on an order, or as a cross-sell on an exchange (where the till makes no such offer) waits for a manager to type its unit.
- On release 26.12.0, a plan kept on an exchange priced at *Today's price* waits for a manager too. From 27.1.0 it moves by itself.
- Till sales only, from the day of the install.
- A product with no serial number is kept by its sale: look it up by the customer or the sale's number.
- The maker's warranty on the product must be a number of days, such as 365. A plan that counts from its end waits while the field holds words, such as *12 months*, and says so (unless the unit's serial number has a warranty date of its own).
- It refunds nothing by the time left. A plan's refund is the till's, at the price paid.
- Registering the plan with a maker or an insurer is yours to add.

## Tell the customer
Sell the plan as you do today. When a customer comes back, type the serial number: iVendNext says whether that unit is covered, by which plan and until when, and prints the certificate. If nothing shows, look for the customer, or type the sale's number from the receipt: a plan can still wait for its unit.
