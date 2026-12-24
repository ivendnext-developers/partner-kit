---
id: kitchen-times-by-station
title: How long the kitchen took, by station and hour
area: reports
topic: reports-and-bi
asks: Friday's tables waited; was it the grill or the fryer, at seven or at nine, and how many tickets were late
status: ready-with-limits
door: station-ticket
blocked-by: -
recipe: recipes/kitchen_screen.md
sample: samples/s59_kitchen_screen
request: -
verified: 2026-12-24 · our test bench, through the till's own Send, taps, voids and free dishes, each figure equal to the count by hand, and a night of 600 tickets at a store in another time zone
related: kitchen-screen-reads-station-tickets, dishes-taken-off-after-sending
---
## What you build
The App library's Kitchen screen answers it as listed. Each morning it writes one record a store for the day that ended at 05:00: the tickets sent, how many were timed, the average minutes from *Send* to the cook's tap on *Ready*, how many were late by the store's own setting, and the same by station and hour. To build your own, count the tickets from the till's kitchen orders and take the times from its kitchen tickets, which exist only for a ticket somebody tapped.

## Limits
- It needs a kitchen that taps its screens. A station with only a printer is counted and not timed.
- The times are as good as the taps: ten tickets tapped *Ready* at the end of the rush read long.
- Dishes sent together share one ticket and one tap, so a main held back for the starters reads late.
- Dishes sent while the till is offline never reach a screen: they are counted apart and not timed.
- No staff member is named.

## Tell the customer
Each morning the manager sees yesterday's kitchen: how long each station took, by hour, how many tickets were late, and how many of them the cooks timed.
