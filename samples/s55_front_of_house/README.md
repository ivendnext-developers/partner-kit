# S55: Reservations

This app keeps a restaurant's reservations in iVendNext Desk, with a waiting list and seating that opens the table's check. It was called *Front of house* until 1.4.0. The host makes a **reservation** for each booking (the store, the date and time, the party size, the guest, and a table if chosen) and keeps a **waiting list** of walk-ins. **Book** reserves the table for the party's stay, and refuses a booking that overlaps another, naming the other one. **Seat** opens the party's check on the till at its table, once, never twice; if the guests ordered from a phone first ([S56](../s56_guest_ordering/README.md)), it keeps the check their phone opened. **No-show** and **Cancel booking** free the table that the booking reserved. For a waiting party set to *Table ready*, the app can text the guest. Each press writes the next booking of every table at the store onto the till's tables. The till's floor, its plan of the store's tables, then shows each booked table as *Booked* with its time, so a server does not seat a walk-in there. Only the host role sees a guest's details, and the service never reads them. When **Seat** finds a check open at the table, the service reads that check, dishes and kitchen notes included, and uses only its source, its time and its number of guests.

![Reservations: each booking's date, time, guest, party size and table, the latest date first](screenshots/01_list.png)

For tonight's parties, set *Date* to *Timespan → Today* and sort by *Time*: Desk keeps both for that person. A host who opened *Reservations* before 1.3.1 keeps the old sort until they pick *Date* once in the sort button.

**Industries:** Hospitality

## Start from it

```bash
ivn new acme_foh --from s55
```

## What to change

What a partner usually changes:

- **The booking length and deposit:** `minutes` and `no_show_deposit` (the deposit's words) on each row of `PP FOH Store` in `manifest.json`; `second_check` lets a long shared table take a second check.
- **The buttons and what they do:** the five services in `manifest.json` and the rules in `foh.py`.
- **A booking platform:** write its bookings as `PP FOH Reservation` records through the record API.
- **A reminder:** a Notification the retailer sets up for the day before. Table-ready SMS is a Notification on `PP FOH Waitlist Entry` (*Value Change* on *Status*), never the app.
- **The record types' names:** `FOH_PREFIX` for the service.

More: the [recipe](../../recipes/front_of_house.md).

**Who needs a licence:** a Desk user for hosts; cashiers need no licence beyond their till. Guests: none.

**The customer sets:**

- the tables on the till's floor: *Retail Floor Section* and its *Retail Floor Place* records, with **Table Service** ticked on the store's till (its POS Profile);
- one `PP FOH Settings` record for the company, with a row per store;
- the role **PP FOH Host**, for hosts and managers;
- an SMS provider, if the app texts guests.

The app's user needs nothing: the install makes it (the manifest's `app_user_rights`). The user gets a separate Retail Permission that has only *open a check* and *see the checks*, **Is Device User**, a row for every store (on the store's Table Service till, if it has one), and a Shift Profile.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, make a reservation with a table, press Book, then Seat.
- The party's check opens on the till at that table; add dishes and take the payment.
- For a deposit, take 50.00 from a guest under **Customers**, **Take a payment**, and choose that sale on the reservation. When the table pays, put the guest on the sale, 50.00 **On Account** and the rest on a card: the deposit is off the guest's money on file, and nothing is owed.
- Close the till day when you are done.

## Versions

### 1.4.0

Manifest 0.5.0. The app is now called *Reservations*. Its prefix, record types, address and `SOURCE` stay, and so does the group *Front of house* under a sale's connections: a site refuses an update that changes a link.

- **The amount beside *Deposit sale* reads *Paid on that sale*.** It was called *Deposit*, and it is everything the guest paid there. A guest who owed 40.00 and paid 100.00 left a deposit of 60.00; the booking, the check and the no-show note said 100.00. The check's label now says *deposit on file* with no amount. A till shows a table's name and not the label, so **Seat**'s answer tells the host to tell the cashier, who reads the figure as *Money on file* on the guest's card. The no-show note says what was paid, and that an older bill may have taken part of it.
- **A deposit comes off by itself.** iVendNext takes a guest's money on file off a sale put *On account*, up to what is put there, at once. It takes any sale of theirs, a lunch in between too; the bill of an order takes only that order's own deposit. The words no longer send an accountant to *Payment Reconciliation*. Measured on releases 26.12.0 and 27.1.0.
- **Seat keeps a check that a phone opened.** A party that ordered from a phone ([S56](../s56_guest_ordering/README.md)) before the host pressed **Seat** was refused at its own table, and its booking stayed *Booked*. When the table's one check came from a phone in the last half hour, the first press now asks whether it is this party's, because only the host can see that. The second press keeps it. The answer says what to put right at a till: the number of guests, and the deposit. The app may read a check and never change one, so a person does that. A store that lets a table take a second check gets one opened beside it, as before.
- The first and third work from the service alone, before a site takes the new manifest; the field's name comes with the manifest.

### 1.3.3

Manifest 0.4.3.

- The service's message and the manifest's description say *Is Device User*, the User record's check box for a till or a handheld (*Is POS User* before iVendNext release 26.12.0). No logic changed.

### 1.3.2

Manifest 0.4.2.

- The *Table* list on a reservation and on a waiting party shows only the chosen store's tables, so a New York host never picks Portland's *Table 6* from a chain's three. **Book** refuses a table of another store (a store changed after the table was chosen, or a booking written by a platform): *"Not booked: Table 6 is a table at Portland, not at New York. Choose a table at New York, save, then press Book again."*; the reservation goes back to *Requested*. The till already refused **Seat** for such a table.

### 1.3.1

Manifest 0.4.1.

- *Reservations* opens on the latest date first and shows each booking's date beside its time, so a host reads tonight's parties without mixing them with last week's; for one evening, set *Date* to *Timespan → Today* and sort by *Time*.
- *Cancel booking* and *No-show* say the table is free again only when the booking reserved it. A reservation that was never booked leaves its table to the booking that reserved it. Their prompts now ask *Cancel this booking?* and *Mark this booking a no-show?*.
- Desk shows plain names (*Reservation*, *Waitlist entry*, *Host*, *Front of house settings*) through the manifest's `translations` block. The stored names are unchanged: an installed site keeps its records.

### 1.3.0

Manifest 0.4.0. Needs POS build `2.1.0.697` or later.

- Each press updates the floor for the whole store. The service reads the store's tables and its booked reservations once, and writes each table whose next booking changed, usually none, one or two. The next press anywhere in the store shows three cases correctly on the floor: a booking that ended with no press, a booking moved to another table in the list, and the day you update. There is nothing to press again.
- A booking's time is the store's local time. Where the store's Warehouse has a *Time Zone* (the one its receipts print in), the service reads the booking in that zone and writes the floor in the site's time. So a Portland store on a New York site reads a 7pm booking at 7pm. *Seat* checks a booking due within the party's stay on the store's clock too. A store with no zone keeps the site's time, as before.
- `role_rights` give **PP FOH Integration** *Read* on *Warehouse*. On a site that has not updated the app yet, the store keeps the site's time.
- At a store that uses the app, reserve a table with a reservation. Each press sets every table's *Held From* and *Held To* from the store's reservations. So the next press clears a reservation that someone typed on the table manually, or that another app wrote.
- The till shows a booking from the start of its day on the site's calendar. At a store west of its site, a booking late in the evening can fall after the site's midnight (21:30 in Portland is 00:30 in New York): the floor shows it from that midnight.

### 1.2.0

Manifest 0.3.0. Needs POS build `2.1.0.697` or later (the till's tables carry a booking's times).

- A booked table reads *Booked* with its time on the till's floor. *Book*, *Seat*, *No-show*, *Cancel booking* and *Change booking* each write the table's next booking (its start and end, never the guest) on its *Retail Floor Place*, or clear them when it has none. The floor shows it from the start of the booking's day until it ends, and the table still opens.
- Press *Seat* or *No-show* on each booking as the evening goes, so the floor moves on to the table's next booking; one that ends without a press lapses by itself. On the day you update, press *Book* again on the day's booked reservations so the floor shows them.
- `role_rights` give the app's role **PP FOH Integration** *Read* and *Write* on *Retail Floor Place*. On a site that has not updated the app yet, the press still books, seats or frees as before, and says it did not update the floor.

### 1.1.2

Needs POS build 2.1.0.682 or later. Manifest 0.2.2.

- The manifest's `app_user_rights` make the app's user at the install, with a separate Retail Permission that has only *open a check* and *see the checks*, **Is Device User**, a row for every store (on the store's Table Service till, if it has one), and a Shift Profile. So the administrator sets nothing up manually (a user already set up manually stays as it is).

### 1.1.1

Manifest 0.2.1.

- The *Seat key* help says what the service does: set when Seat opens the table's check and kept with it, so a second press returns that check; cleared when Seat is refused.
- `role_rights` give **PP FOH Host** *Read* on *Retail Floor Place* and *Select* on *Warehouse*, *POS Invoice* and *Customer*, so a host needs no Role Permissions step.

### 1.1.0

- The set-up words say the install switches the feed on and gives the role its reads (POS build `2.1.0.691` or later). The app does what it did.

### 1.0.3

- *Seat* says what to fix when the till's floor refuses the app's user, for example a user with no register at that store: *"Not seated: the app's user is not assigned to register …"*. Before, the host read *did not answer in time*.

### 1.0.2

- When iVendNext refuses one of your service's calls, or does not answer it, the press's line in your service's log says which call. It also gives iVendNext's status and words when it gave them (for example *Could not find Company*). The host still reads *did not answer in time*; the cause is in the log (on CitiXsys hosting, your function's log).

### 1.0.1

- Hosts at different stores no longer wait for each other; *Seat* and *Change booking* ask no confirmation.

### 1.0.0

- First version in the kit: reservations, a waiting list and seating that opens the table's check.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
