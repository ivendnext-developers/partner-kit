# Kitchen screen: a screen per station, an expo screen and a Now serving board

A kitchen screen shows the tickets a station must make, and a cook taps each one as it is done. Every restaurant past the first one runs its kitchen from screens. The till already sends each kitchen station a ticket when a cashier or a server presses *Send* (a counter sale or a table's check), and prints it on the station's printer. What the kitchen does not have is a screen that shows those tickets, lets a cook mark them done, and tells the counter what is ready. This recipe gives each station a screen, the pass an expo screen, and the dining room a *Now serving* board, using the till's tickets.

**Reference implementation:** `samples/s59_kitchen_screen/`.

**When to use it.** Use it in any store whose till sends to kitchen stations: quick service, full service, a bar, a café, a cloud kitchen, a hotel's restaurant. The stations are the till's *Kitchen Stations*. Each dish reaches its station by the station set on the item, its item group or the register. The register that sends lists each station under *Kitchen Printers*, with its printer, or with no printer for a station that has a screen only.

**The four rules, here.** No code runs inside the retailer's iVendNext. One address is called, your service: by the *Make link* button, and by each screen's page. The screens read and move tickets only through the till's station-ticket door (`station_tickets`, `station_ticket_move`), as the app's user, with one right: *May Work a Kitchen Screen*. Each morning the service also reads the till's kitchen and check records for the [kitchen times](#kitchen-times); it never writes them. Sold out goes through the till's item availability (`item_availability`, `set_item_availability`), at the screen's store only. The service never voids, comps or changes a line, and never sends a price.

**Who needs a licence** for *Kitchen screen*: the app itself needs none. Its people: none for the screens, which open by a link; a Desk user for the manager who makes the links and for whoever reads the kitchen days; servers need no licence beyond their till. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the kitchen and the counter see

| | |
|---|---|
| A station screen: the grill's tickets, oldest first, each with its timer and one button | ![The grill's station screen](../samples/s59_kitchen_screen/screenshots/01_station.png) |
| The expo at the pass: each order's tickets together, and what is still to make | ![The expo screen](../samples/s59_kitchen_screen/screenshots/02_expo.png) |
| The *Now serving* board on a TV | ![The Now serving board](../samples/s59_kitchen_screen/screenshots/03_board.png) |

## Steps

### Settings

1. Install the manifest. It adds the settings (one per company, with a row per store), the screen record and its stations table, the roles **PP KSC Manager**, **PP KSC Times Reader** and **PP KSC Integration**, the button *Make link* and its service, and the feed registration that makes a separate user for the app (`pp_ksc@integration.example` (or `pp_ksc@integration.invalid` where an install before release 27.1.0 made it)).
2. You set up nothing for the app's user. The manifest's `app_user_rights` set it up under the one consent:
   - a Retail Permission for the app, **PP KSC Integration**, with **May Work a Kitchen Screen** and nothing else;
   - **Is Device User** beside *Is Desk User*;
   - a row for every store (on the store's Table Service register if it has one, or else its first register by name);
   - any Shift Profile.

   The page [package install](../contracts/pages/package_install.md#the-apps-own-user-at-the-till) has the rest. The site hands the key to a hosted service itself. For a service you run yourself, the install shows the key once to whoever installed, and **Generate Keys** on the user makes a new one. A chain that wants the app at fewer stores removes rows on the user; unticking *Is Device User* takes the app off the till, and to put it back tick it again and add the store rows on the user.
3. The manifest's `role_rights` give **PP KSC Integration** **Read** on *POS Profile* (so a ticket in the store's usual service mode shows no pill and *To go* stands out; registers that default to different modes keep every pill) and on *Item* (so a cook can find any dish by name), and on the five record types the [kitchen times](#kitchen-times) are read from. **Sold out** needs one more grant, only if the kitchen should mark dishes sold out: in **Role Permissions Manager**, give **Read**, **Write** and **Create** on *Retail Item Availability*. The app marks only the screen's store.
4. On **PP KSC Settings**, one row per store: *Sold out from the screens*, *Warn after* and *Late after* (8 and 15 minutes to start), the screens' look (*Dark*), an accent color, the screens' language, *Ticket size* (*Standard*) and *Board shows tables* (off: the board shows counter sales' numbers only).

### Screens

5. Give **PP KSC Manager** to whoever sets up the screens. The manifest's `role_rights` already give it **Select** on *Warehouse* and *Retail Kitchen Station*. The manager makes a **PP KSC Screen** for each screen, with its name, its kind (*Station*, *Expo* or *Board*), its store and, for a station screen, its stations (one, or a few on a small kitchen's screen). A manager of one store gets a **User Permission** on *Warehouse* for that store, so their screens reach that store alone. That permission scopes every store-linked record they open, as for any store-scoped user. **Make link** (on one record, or on many ticked in the list) writes the screen's number and its link. The manager opens the link on the screen's browser, full screen.
6. To replace a link that leaked, press **Make link** again on that record: its number goes up by one and a screen open with the old link stops within 15 seconds. Changing a screen's kind, store or stations stops its link until *Make link* is pressed again.

### A service

7. The till sends. Each station's screen reads its store's board every 3 seconds. It shows its stations' tickets that are not yet bumped, oldest first. Each ticket shows:
   - the call number (the table, or the sale's number);
   - the sale's service mode as the till names it (*To go*; none for the mode that every register of the store defaults to);
   - the till and the time waited;
   - each dish with its choices under it, the guest and course, the note, and the allergen line.

   The timer turns amber, then red, with *Late soon* and *Late* beside the color. The tickets size with the screen (about 4 across a 10-inch tablet, 5 on a TV); **A−** and **A+** change them on that screen, kept on that device over the store's *Ticket size*. The screen shows whole tickets only: the rest wait behind *+N more tickets* and the page buttons, and a ticket taller than the screen shows *+N more dishes*, which opens it whole.
8. One tap moves a ticket one step, through the door: *Start*, *Ready*, *Bump*. The service reads the board first and refuses a ticket of another station or another store, a skip and a step back; the door answers a double tap as *already*. A void ticket shows *Void: stop making* with its dishes struck through; the cook bumps it. *Recall* shows the tickets bumped in the last 30 minutes, read only.
9. The expo shows one card per order, each station's ticket inside it, and *Still to make* across the top (each dish's quantity over the tickets not yet ready, less what a void of the same order cancels). **Bump order** appears when every station's part is ready, and bumps them all.
10. The *Now serving* board shows *Preparing* and *Ready*: an order is ready when every station's ticket of it is ready or bumped, and it leaves when all are bumped. Call numbers only, no dish.
11. **Sold out:** a cook taps *Sold out* and marks a dish on the board's tickets, or types part of any dish's name and marks one nobody has ordered yet; the service calls `set_item_availability` for the screen's store, and the tills stop selling it within about a minute (a till's sale is refused; a line an app adds to an open check is refused when the check is paid; a till that is offline sells it until it syncs). The same list clears it. When the till answers that a cleared dish still does not sell (head office has it sold out for every store, or it is outside the store's hours for it), the row says so, and why.

### Kitchen times

![A kitchen day in Desk: tickets, how many were timed, the average minutes, how many were late, and the same by station and hour](../samples/s59_kitchen_screen/screenshots/04_kitchen_day.png)

12. Every hour the service looks for a store whose day has ended and has no **PP KSC Kitchen Day** yet, and makes it. A day runs from 05:00 to 05:00 on the store's own clock (the Warehouse's *Time Zone*, else the site's), so a kitchen that closes at one in the morning has one Friday. The record is made from 06:00: the last tickets have an hour to be tapped. A day missed in an outage is made afterwards, up to seven days back. On CitiXsys hosting the clock is `app.json`'s `schedule`; on a server of your own, run `python3 service/app.py --pass <settings file>` every hour.
13. **Count from the orders, time from the taps.** `Retail Kitchen Order` holds what each ticket carried (its `lines`: *kind*, *ticket*, *station*, *sent at*); `Retail Kitchen Ticket` exists only once a cook has tapped it. So a ticket nobody tapped has no record: count the tickets from the orders, and say how many were timed (*48 of 60*). A station with only a printer reads *0 timed*, and its minutes stay blank. On the day's own record the average is a number, so that a chain can sort its stores by it: it is 0 when nothing was timed, so show *Timed* beside it.
14. **Four things that are not a ticket to time.** A line of kind *Void* is the slip that takes a dish off: it has a ticket number of its own, and a cook may tap it. Ticket number 0 is a dish sent while the till was offline. State *failed* is a ticket the till's printer reported unprinted: its dishes go on the next one. And a ticket is late by its tap on *Ready*, never by its *Bump*.
15. **The dishes that came off.** A *Void* line is a dish taken off, with its station and time. **The till asks for no reason** when a dish is taken off (release 26.12.0), so expect none: the check's own history (`Retail Open Check Event`, `check_void_line`, its `detail`) says *voided*, or the reason an app of yours gave when it voided the line, matched by the kitchen order and the check's line. A dish given free prints no slip: it is `check_comp_line` in the same history, with the reason the till asks for and *sent* saying whether the kitchen had it, and its dish and station come from the check's line and the order it was sent on. The `detail` also names who approved it: S59 leaves that out, and names no staff member anywhere.
16. Read by day, never by record: filter the orders by their own `modified` and `creation` (both are indexed) beside the lines' `sent_at`, in one read a store (`lines.ticket`, `lines.station` … in `fields`). 600 tickets of three dishes came back in 19 ms on our test bench.
17. Give **PP KSC Times Reader** to whoever reads the days, with a **User Permission** on *Warehouse* for their store. They open **Kitchen day** for the times, and **Dishes taken off** for the dishes; it opens on the last 30 days, and **Add Group** there with *Dish*, *Sum* and *Quantity* adds them up by dish.

## What the retailer does

Day to day the tills send as before; the kitchen taps tickets on its screens; the counter reads the board; the manager reads yesterday's *Kitchen day* in the morning. The app never voids, comps, changes or prices a line: those are a manager's decisions, at a till.

## Limits

- A ticket is on the board only when the till sent it to its station: a station the sending register does not list under *Kitchen Printers*, or one whose printer refused it, has no ticket (a station listed with no printer is a kitchen screen and has one).
- A screen needs the internet. Tickets a till printed while the store was offline are on paper only and never reach the board.
- A ticket the till's print agent later reports unprinted leaves the board without a bump; its dishes come back on the next *Send*.
- A screen reads every 3 seconds: a new ticket shows within about 4 seconds. Its corner shows *Last read* in amber when its last good read is older than 15 seconds.
- A recalled ticket is shown again, never moved back to ready (the door has no step back).
- Sold out needs the item-availability right (read, write and create). A store with separate hours for a dish stays sold out while head office has it sold out for every store: *Available again* at that store leaves it sold out, and the screen says so. To sell it there anyway, a manager clears the store's hours in Desk, and types them in again once head office lifts the mark: until then the dish sells all day there.
- A dish already sold out that no ticket on the board names is listed by its name (from the till's sold-out record), or by its item code when the record has none.
- A line of a sold-out dish that reaches an open check by another way (an app adding to a check) is refused when the check is paid, not when it is added.
- Kitchen times are as good as the taps: a cook who taps ten tickets *Ready* at the end of the rush makes them read long. Dishes sent together share one ticket and one tap, so a main held back for the starters reads late.
- Dishes a till sent while offline are counted on the day the till is back online, and are never timed.
- *Dishes taken off* is not a list of bad cooking: a mistake at the till and a birthday are on it.
- On a weekend when the clocks change, a store whose zone changes on another day than the site's reads an hour off in *Hour*, and a ticket open across the change is not timed right.
- Allergens show only where the store's receipt theme shows them on the item.

## Technical notes

- **The link is an authorization.** A screen's link carries the site, the screen record, its number and an HMAC-SHA256 signature of the three with the *Make link* subscription's secret (`#s=…&t=<record>.<number>.<signature>`, after `#`). The service checks the signature before it reads anything, then reads the record and refuses a link whose number moved on, or whose kind, store or stations changed since it was made (a hash of the three, written beside the number).
- **What makes a link work is the app's.** The number, the link and what it was made for carry `write_roles` of the app's role and System Manager: a manager cannot lower a number to bring a leaked link back.
- **One read for a store's screens.** A copy of the function keeps a store's board for 1.5 seconds, its sold-out list for 30 seconds, and a verified screen with its store's row for 15 seconds, so the screens of one kitchen that reach the same copy read the retailer's board at most once every 1.5 seconds between them. A move reads the board fresh first.
- **A store's usual mode.** A register with service modes stamps one on every sale, so a ticket in the register's default mode shows no pill: the service reads the store's registers' modes (*POS Profile*, its *Retail Service Mode* rows) once in five minutes. Without *Read* on *POS Profile* every ticket keeps its pill.
- **Calls:** 20 calls a minute per screen to the service. On one copy they make up to 40 reads of the retailer's board a minute for a store (shared by that copy's screens of the store, kept 1.5 seconds), 4 screen-record and 4 store-row re-reads, and 2 sold-out reads when sold out is on (4 while a dish is sold out: the names come with them). A move is a fresh board read and the move; a sold-out tap one call.
- **Live, without a socket.** The door's notice (`mpos_station_ticket` on the site's socket) reaches only a server that keeps that socket open. A function keeps none open between calls, so the page reads every few seconds, as the door's page says to do when the socket is down. A partner who hosts a container can keep the site's socket open (namespace `/<site name>`, `Authorization: token key:secret`, `Origin` the site's address, a `Cookie` with no `sid`) and tell its screens to read at once: S59's `live/` does, and the screens' pages then also reach that container's address. A hosted site's name can differ from its address (the socket answers *Invalid namespace*): read `"sitename"` once from the site's Desk page with the key: `/app`, or `/desk` on a release that moved the Desk. There `/app` answers with a redirect: never follow one with the key; ask `/desk` yourself.
- **The page.** Served by the service (`page.html`, `page.js`, `page.css`, and the kit's `ivn-kit.css`, `ivn-kit.js` and `wall.css`, the wall-screen frame), with a policy that allows nothing from another site and no inline script. Every word the retailer wrote is put on the page as text, never as markup.
