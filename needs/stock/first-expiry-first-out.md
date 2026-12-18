---
id: first-expiry-first-out
title: First-expiry-first-out at the till
area: stock
topic: batches-and-expiry
asks: The till sells the lot that expires first, and a lot too close to its date is warned or refused
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release (the POS Profile's lot fields and the till's lot policy); not run on a site · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
Settings in iVendNext Desk, on the POS Profile: *Lot choice at the till* (*Suggest* proposes the lot that expires first; *Enforce first expiry* needs a manager and a reason for any other lot), *Minimum days left on a lot* and *A lot under the minimum* (*Warn* or *Refuse*). An item can set its own minimum and choice. The lot sold prints on the receipt, and a lot near its date shows its days left in the search. Batch tracking on the item comes first (the card *batches-and-expiry*).

## Limits
- Set Stock Settings *Pick Serial / Batch Based On* to *Expiry*: the POS Profile warns while it is not.
- Offline the till proposes the first-expiring lot and keeps the policy; choosing another lot needs a connection, and the manager's override needs the approve-override right.
- Only the till applies the policy: the API does not.
- A line sold in a pack unit takes one lot for the whole line.
- Not run on a site.

## Tell the customer
The till sells the lot that expires first; another lot needs a manager and a reason, and a lot too close to its date is warned or refused, as you choose.
