# S59: Kitchen screen

This app runs the kitchen from screens instead of paper: a screen for each station, an expo screen and a *Now serving* board. When a till presses *Send*, each station's ticket shows on that station's screen, oldest first, with how long it has waited. A cook taps it **Start**, then **Ready**, then **Bump**. At the pass, where finished dishes leave the kitchen, the expo screen shows every station's tickets of one order together and adds up what is still to make. The *Now serving* board shows the call numbers that are ready. A cook can mark any dish **sold out**, and can find it by name before anyone orders it. The tills then stop selling it within about a minute. A ticket shows the sale's service mode (*To go*). The app never voids a line, gives a dish free, changes a line or moves money.

**The morning after,** the app writes one *Kitchen day* a store: how many tickets were sent, how many were timed, the average minutes from *Send* to *Ready*, how many were late, the same by station and hour, and the dishes taken off or given free after the kitchen had them. A ticket nobody tapped is counted, never timed, so an idle screen does not read as a fast kitchen.

![A kitchen day in Desk: six tickets, all timed, 20.2 minutes on average, six late, and the same for the cold station and the hot line](screenshots/04_kitchen_day.png)

![A station screen on a tablet: the grill's tickets, oldest first, each with its timer](screenshots/01_station.png)

**Industries:** Hospitality

## Start from it

```bash
ivn new acme_kitchen --from s59
```

## What to change

What a partner usually changes:

- **The ticket's look and languages:** `service/page.css` (the kitchen's parts: tickets, the expo, the serving board; the screen's frame is the kit's `wall.css`) and the `WORDS` table in `service/page.js`.
- **The timers:** *Warn after* and *Late after* (8 and 15 minutes unless set), *Ticket size*, *Board shows tables* and *Sold out from the screens* on each row of `PP KSC Store` in `manifest.json`.
- **The screens:** `PP KSC Screen` (kind *Station*, *Expo* or *Board*, its store and its stations) in `manifest.json`.
- **Hearing a ticket within a second:** the always-on service in `live/` (`live/live.py`, `live/app.json`), reached through `KSC_LIVE_URL` on the service. Without it each screen reads every 3 seconds.
- **What a kitchen's day is:** `kitchen_day.py`. It runs from 05:00 to 05:00 on the store's own clock (`CUT_H`), and its record is made from 06:00 (`MADE_H`). A figure of your own (a target for each station, times by course) goes in `figures`.
- **The record types' names:** `KSC_PREFIX` for the service.

More: the [recipe](../../recipes/kitchen_screen.md).

**Who needs a licence:** none for the screens, which open by a link; a Desk user for the manager who makes the links and for whoever reads the kitchen days; servers need no licence beyond their till.

**The customer sets:**

- the stations, as the till's *Kitchen Stations*, each listed on the till that sends (under *Kitchen Printers*, with its printer, or with none for a screen only);
- one `PP KSC Settings` record for the company, with a row per store;
- the role **PP KSC Manager**, for whoever makes the screens (the install gives it *Select* on *Warehouse* and *Kitchen Station*);
- one `PP KSC Screen` for each screen, with **Make link** pressed and the link opened full screen on its browser;
- the role **PP KSC Times Reader**, for the managers who read the kitchen days, each with a User Permission for their store.

The manifest's `role_rights` give **PP KSC Integration** *Read* on *POS Profile* and *Item* (a ticket in the store's usual service mode shows no pill; a cook finds any dish by name) and, for the kitchen days, on *Retail Kitchen Order*, *Retail Kitchen Ticket*, *Retail Open Check*, *Retail Open Check Event* and *Warehouse* (the store's time zone). Only for sold out, give it *Read*, *Write* and *Create* on *Retail Item Availability*. The app's user needs nothing: the install makes it (the manifest's `app_user_rights`). The user gets a separate Retail Permission that has only **May Work a Kitchen Screen**, **Is Device User**, a row for every store, and a Shift Profile.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, press Make link on a station's screen and open the link in a browser.
- Send a check from the till; its ticket shows on the screen. Tap Start, Ready, Bump.
- Close the till day when you are done.
- For a kitchen day, run one hourly pass by hand after 06:00 (`python3 service/app.py --pass service/.env.local`) and open *Kitchen day* in Desk.

## Versions

### 1.4.0

Manifest 0.4.1. An update asks for *Read* on five record types of the retailer's (above).

- **Kitchen times.** A new record, *Kitchen day*, one a store and day, made each morning by a pass every hour (`app.json` `schedule`): tickets, how many were timed, the average minutes from *Send* to *Ready*, late tickets by the store's own *Late after*, the average of the last seven days, and the same by station and hour.
- **Dishes taken off or given free after sending,** with the station, and the reason typed for a free one (the till asks for none when a dish is taken off), on the record and in a list of their own.
- The screens, their links and the settings are as they were. On a site that has not updated, the pass finds no such record and writes nothing.

### 1.3.8

Manifest 0.3.6.

- The manifest's description says *Is Device User*, the User record's check box for a till or a handheld (*Is POS User* before iVendNext release 26.12.0). No logic changed.

### 1.3.7

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.3.6

- A dish marked sold out stops the tills within about a minute, not at once. Words only; the service and the manifest are unchanged (manifest 0.3.4).

### 1.3.5

Manifest 0.3.4.

- Desk shows plain names (*Kitchen screen*, *Kitchen screen settings*, *Kitchen manager*) through the manifest's `translations` block. The stored names are unchanged: an installed site keeps its records.

### 1.3.4

Needs POS build 2.1.0.682 or later. Manifest 0.3.3.

- The screen's frame (header and tools, the board's grid and its empty and note lines, a card, and the timer chip that shows an icon, a word and a color) is the kit's `wall.css`, the kit's wall-screen template, copied beside the page; `service/page.css` keeps only the kitchen's parts. The screen reads as before: the same sizes and states; the expo's cards keep no shadow.

### 1.3.3

Needs POS build 2.1.0.682 or later. Manifest 0.3.2.

- The manifest's `app_user_rights` make the app's user at the install, with a separate Retail Permission that has only **May Work a Kitchen Screen**, **Is Device User**, a row for every store and a Shift Profile. So the administrator sets nothing up manually (a user already set up manually stays as it is).

### 1.3.2

Manifest 0.3.1.

- `role_rights` give **PP KSC Integration** *Read* on *POS Profile* and on *Item*, and **PP KSC Manager** *Select* on *Warehouse* and *Retail Kitchen Station*: the install does what the retailer's administrator did manually. The write on *Retail Item Availability* stays the retailer's choice.
- The words say a station with no printer is a kitchen screen: list it on the sending till's *Kitchen Printers* with no printer. Offline, its tickets print on the till's paper and do not show on the screens.

### 1.3.1

- A ticket in the mode that every till of the store defaults to shows no pill (the till stamps a mode on every sale), so *To go* stands out. Tills that default to different modes keep every pill. The app's role needs *Read* on *POS Profile*; without it every ticket keeps its pill.

### 1.3.0

- A cook finds any dish by name in *Sold out* and marks it before anyone orders it (the app's role needs *Read* on *Item*; without it the list keeps the board's dishes and says why).
- A ticket and an expo card show the sale's service mode, as the till names it (*To go*).
- When *Available again* leaves a dish sold out (head office has it sold out for every store, or it is outside the store's hours), the row says so, and why.

### 1.2.0

- The set-up words say the install switches the feed on and gives the role its reads (POS build `2.1.0.691` or later). The app does what it did.

### 1.1.1

- A cook's quick second tap goes through.

### 1.1.0

- Kitchen screens update within a second, through a small always-on service beside this one (live/).
- The sold-out list names a dish no ticket on the board names, by its item name.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.0.0

- First version in the kit: station screens, an expo and a Now serving board that fit the screen.
