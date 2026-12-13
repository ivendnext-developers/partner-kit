---
id: send-to-the-kitchen-by-course-and-station
title: Orders sent to each kitchen station, course by course
area: till
topic: till-screen
asks: Each dish goes to its station's printer or screen, and starters go before mains
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: table-floor-and-open-checks, kitchen-screen-reads-station-tickets
verified: read 2026-12-13 · the help site's *Running a service* and *Switch on your restaurant* and the till's code in the December release; not run on a site
---
## What you build
Settings in iVendNext Desk: a Retail Kitchen Station for each station, the station on each item or item group, and the station's printer on the POS Profile. The server gives each line a guest and a course; *Send* sends one course or all, and each station gets its ticket at its printer, its kitchen screen, or both. A manager's void of a dish sends a void ticket.

## Limits
- An item with no station anywhere is not sent.
- Offline, a counter sale's tickets print through the device's own print window and do not reach the kitchen screens.
- A kitchen screen is our Kitchen screen app (the card *kitchen-screen-reads-station-tickets*).
- Not run on a site.

## Tell the customer
Each dish reaches the station that makes it, course by course, on paper or a kitchen screen.
