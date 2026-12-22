---
id: optical-prescription-at-pay
title: Lenses sold only against an eye prescription in date
area: till
topic: questions-during-the-sale
asks: Contact lenses and prescription spectacle lenses are sold only to a customer whose eye prescription is on file and still valid
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/optical_prescriptions.md
sample: samples/s42_optical_prescriptions
request: -
verified: read 2026-12-18 · the help site's optical page, the App library's card (1.0.9), sample S42's service and the till's check contract in release 26.12.0; not run on a site
---
## What you build
Eye prescriptions as the retailer's own records (spectacles or contact lenses, the test date and *Valid until*, each eye's values), a mark *Sold against a prescription* on the lens item groups, and a service that answers the check before payment. A marked line is paid only when the sale's customer has a prescription of its kind in date; otherwise the cashier reads which line, and the day the last one ran out. The service reads two fields of a prescription (its kind and *Valid until*), never a lens value.

## Limits
- Answered when the cashier presses Checkout, not when the line is entered; the same check runs when an order or a layaway is placed or changed, on its lines. A refund is never refused.
- A Sales Invoice made in Desk is not checked; a sale booked outside the till through the API is refused.
- When the service is down, or the till is offline, the sale is paid and flagged for review.
- 10 seconds at most for one pass of a POS Profile's checks; this app takes one per profile.
- An insurer's or vision plan's share of the payment is not part of it.

## Tell the customer
Your tills sell contact lenses and prescription lenses only to a customer whose prescription is on file and in date, and say which line and why when it is not.
