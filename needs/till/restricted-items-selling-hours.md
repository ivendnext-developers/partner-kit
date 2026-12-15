---
id: restricted-items-selling-hours
title: Restricted items sold only in permitted hours, by store and day
area: till
topic: limits-on-a-sale
asks: Our tills must refuse alcohol and other restricted items outside the hours our licence allows, with different hours on some days and no sale at all in a store without the licence
status: ready-with-limits
door: capture-on-event
blocked-by: -
recipe: recipes/age_check.md
sample: samples/s37_age_check
request: -
verified: 2026-12-15 · laptop (tests and canaries)
---
## What you build
A table of selling hours on your app's settings record: an item group (it covers the groups below it), a store (blank: every store), a day (blank: every day), and the hours. At the scan of a restricted item outside its hours your service refuses it and says when it is sold today; at Pay it refuses the line, before any age check, so an item picked from a list or a sale started before the cut-off is held too. A row with no hours is *not sold that day*, which is how a store without the licence is set. The time counts on the store's own clock.

## Limits
- The hours hold at the till only: a web order is never a till sale, so no check sees it.
- Offline, or with the service down, the item goes on and the sale is paid, flagged.
- No manager's override: a store with other hours sets its own rows.
- A window past midnight (10:00 to 02:00) counts its hours after midnight on the next day, whatever that day's rows say.
- The scan refuses only items with an age or in a group named on the scan service; Pay refuses every line out of hours.

## Tell the customer
The till refuses alcohol and other restricted items outside the hours each store may sell them, says the cashier when they are sold, and every refusal is in the till's extension log.
