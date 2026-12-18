---
id: loyalty-ours
title: Loyalty with iVendNext's own programme
area: customers
topic: loyalty-and-wallets
asks: Customers earn and spend loyalty with iVendNext's own programme
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
app: ivend_loyality = iVendNext Loyalty
verified: read 2026-12-13 · the App library's iVendNext Loyalty card, the help site's *Loyalty* and *What Still Works and What Is Refused*, and the loyalty app's and the till's code in the December release; not run on a site · read 2026-12-18: release 26.12.0's notes (the lines marked 26.12.0, not run)
---
## What you build
iVendNext Loyalty, our App library app, set up in Desk: Loyalty Setup, the levels, and plans that award loyalty points by item, item group, bill value or bill quantity, with extra on special days; each member customer is ticked *Loyalty Member* with a programme. Loyalty points are earned when the sale is booked, the till shows the customer's balance and level, and the customer pays part of a sale with loyalty points. The kit has no recipe for it.

## Limits
- Offline, the till refuses loyalty points as a payment; a sale rung offline earns its loyalty points when it reaches iVendNext.
- A redemption spends the oldest loyalty points first (release 26.12.0).
- Only an active plan awards loyalty points, at the stores and dates it names.
- A return of a sale paid partly with loyalty points gives back their share of what comes back, and the rest in money; a sale paid with loyalty points and returned in parts gives back all the loyalty points it redeemed.
- A member can buy and earn at another company's store on the same site; spending loyalty points there is refused.
- A plan can leave out lines with a price override, an override above an amount, or a discount override; an excluded line's tax earns no loyalty points.
- The app's four notifications go by e-mail to the customer's address; the loyalty points e-mail goes only when a sale earned or redeemed loyalty points.

## Tell the customer
Customers earn loyalty points on what they buy and spend them at the till, with their balance and level on screen; loyalty points are spent only while the till is online.
