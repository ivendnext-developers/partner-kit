---
id: kitchen-screen-reads-station-tickets
title: A kitchen screen reads a station's tickets and moves them
area: integrations
topic: outside-systems
asks: Our kitchen screen shows each station what the tills sent, the cooks tap a dish started, ready and bumped, and a board tells the guests whose order is ready
status: ready-with-limits
door: station-ticket
blocked-by: -
recipe: recipes/kitchen_screen.md
sample: samples/s59_kitchen_screen
request: -
verified: read 2026-12-13 · the help site's *What iVendNext offers a restaurant*, the App library's Kitchen screen card and the till's code in the December release, for the screen-only station and the phone orders (not run on a site); run by the product 2026-10-29 through the API and the site's live socket (a Send told the user's server within 0.1 s; read, move, repeat and refusals held); run by kit sample S59 2026-10-30 on a test site at POS 2.1.0.669 (two stations with printers: Send, moves, a void, the expo bump, table names and sold out held)
related: kitchen-times-by-station, open-check-from-an-app, call-centre-orders-by-district
---
## What you build
The App library's Kitchen screen answers it as listed: a screen per station, an expo screen at the pass with *Bump order*, a *Now serving* board, and sold out marked from any screen. A screen of your own is built on the *station ticket* door (`station_ticket/1`) through `ivendnext_mpos.api.v1`: `station_tickets` reads a station's board (every ticket sent in the last 12 hours that is not bumped, and those bumped in the last 30 minutes), `station_ticket_move` moves one ticket one step (`new`, `started`, `ready`, `bumped`; the same step twice answers `already`), and the notice `mpos_station_ticket` on the site's live socket names the store and station that changed. `set_item_availability` marks an item sold out at a store. The calls, rights and refusals are on the station ticket page (`contracts/pages/station_ticket.md`).

## Limits
- The retailer sets up *Kitchen Stations* in Desk and lists each station on the sending register's Kitchen Printers, with its printer, or with none for a station that has a screen only. A station the register does not list gets no ticket.
- A phone order sent from a submitted Sales Order with *Send to kitchen* reaches the same boards, named by the order. Not run.
- Your app's user needs *May Work a Kitchen Screen* in a Retail Permission and its store row, or your manifest declares it in `app_user_rights`. One integration user for each kit app: a user that ever enrolled a till device is refused (`DeviceRequiredError`).
- The notice comes only to a long-running server of yours on the site's Socket.IO socket at `/socket.io` (namespace `/<site name>`, `Authorization: token <key>:<secret>`, `Origin` the site's own address, a `Cookie` with no `sid`), never to a function or a page on another address. A hosted site's name can differ from its address: its Desk page (`/app`) names it as `"sitename"`.
- No cursor: every read is the whole board. Read it on every notice and every few seconds.
- Tickets a till printed while the store was offline never reach the board; offline, a screen-only station's tickets print on the till's paper.
- Your screen moves tickets only: it never voids, comps or changes a line, and a ticket carries no price. A `void` ticket names the dishes voided: strike them, and leave them out of a *Now serving* count.
- A sold-out mark needs read, write and create on *Retail Item Availability*, and is fenced to your user's stores (a user with no store row is head office, and marks every store); the read answers any store's items.

## Tell the customer
Each station sees on its screen what the tills sent; the cooks tap a dish through and the board shows the guests whose order is ready. A station that keeps its printer still works when the screen or the network is down.
