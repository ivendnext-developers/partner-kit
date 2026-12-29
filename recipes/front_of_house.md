# Reservations, a waiting list and seating

A restaurant's host takes bookings on the phone, keeps walk-ins waiting in order, tells a party its table is ready and seats it. The till already keeps a table's running order (the open check) and the floor's tables. It does not keep the evening before the party sits down. This recipe gives the host these tools in iVendNext Desk:

- a diary of bookings and a waiting list;
- a guard that stops two bookings of one table at the same time;
- a record of each no-show;
- a link from a booking to the sale that took its deposit;
- a **Seat** button that opens the table's check through the till's open-check door, so the server finds the table on the floor with the party's size.

**Reference implementation:** `samples/s55_front_of_house/`.

**When to use it.** A store with *Table Service* on its register (full service, a bar that takes bookings, a hotel's restaurant). The tables are the till's floor: *Retail Floor Section* and *Retail Floor Place*, set up in Desk. A deposit is the till's customer advance. A booking platform or a messaging provider that you choose comes on top (*Make it yours*, below).

**The four rules, here.** No code runs inside the retailer's iVendNext. One address is called, your service, and only when the host presses one of the buttons. The service opens a check only through the till's door (`check_open`), as the app's user, with the two rights the app asks for: *open a check* and *see the checks*. A guest's name, phone, customer and notes are fields only the host role reads, so they never reach your service: the app's user can neither read them nor search on them.

**Who needs a licence** for *Reservations*: the app itself needs none. Its people: a Desk user for hosts; cashiers need no licence beyond their till. Guests: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the host and the server see

| | |
|---|---|
| A reservation after **Book**: *Booked*, its time and table read-only | ![A booking after Book on a demo site](../samples/s55_front_of_house/screenshots/02_booked.png) |
| A second booking for the same table, refused: *What the app says* names the first | ![A clashing booking refused](../samples/s55_front_of_house/screenshots/03_refused.png) |
| After **Seat**: the booking seated, its check open on the till | ![A booking after Seat](../samples/s55_front_of_house/screenshots/04_seated.png) |
| The till's floor: the seated party's table, its check open with the party's size | ![The till's floor on a counter screen](../samples/s55_front_of_house/screenshots/05_floor_counter.png) |
| The waiting list: walk-ins in the order added; **Table ready** sends the guest an SMS; **Seat** | walked on the program bench (no SMS provider on the demo site) |

## Steps

### Settings

1. Install the manifest. It adds the settings (one per company, with a row per store), the reservation, the waiting-list entry, the roles **PP FOH Host** and **PP FOH Integration**, six buttons and their five services, and the feed registration that makes a separate user for the app (`pp_foh@integration.example` (or `pp_foh@integration.invalid` where an install before release 27.1.0 made it)).
2. You set up nothing for the app's user. The manifest's `app_user_rights` set it up under the one consent:
   - a Retail Permission for the app, **PP FOH Integration**, with **open a check** and **see the checks** only;
   - **Is Device User** beside *Is Desk User*;
   - a row for every store, on the store's Table Service register if it has one (or else its first register by name: set the same register in step 3, or change the row on the user);
   - any Shift Profile.

   The page [package install](../contracts/pages/package_install.md#the-apps-own-user-at-the-till) has the rest. The site hands the key to a hosted service itself. For a service you run yourself, the install shows the key once to whoever installed, and **Generate Keys** on the user makes a new one. A chain that wants the app at fewer stores removes rows on the user; unticking *Is Device User* takes the app off the till, and to put it back tick it again and add the store rows on the user. Without *Is Device User* the till answers *"You are not assigned to this outlet."* Never give it write on *Floor Section*: that is every check verb, a comp included.
3. On **PP FOH Settings**, one row per store: **the same register** that the app's user has there, the usual booking length (90 minutes to start), whether a table with an open check may take a second check, and the **No-show deposit** rule (*Keep it* or *Return it*).
4. Give **PP FOH Host** to the hosts and managers: the manifest's `role_rights` already give it **Read** on *Retail Floor Place* and **Select** on *Warehouse*, *POS Invoice* and *Customer*, and, the same way, **PP FOH Integration** (the app's role) **Read** and **Write** on *Retail Floor Place*, for the table reservations on the floor (step 5). Press **Connect again** on the app's package record if the site could not reach the app.

### Reservations

5. The host makes a reservation and saves it, and its status reads **Requested**. **Book** reserves its table. No other *Booked* booking of that table may overlap it, each counted from its start for its length (a booking that runs past midnight included). A seated party keeps its table through its open check. The service refuses a clash, naming the other booking's number and time, and the reservation stays *Requested*.

   Once a booking is *Booked*, the form keeps the time, the length and the table read-only. **Change booking** releases the reservation so the host can change them, and *Book* reserves the new ones. (A change made through the list's *Edit* or the API is checked only at the next *Book* or *Seat*.)

   The list opens on the latest date first, with each booking's date and time. For tonight's parties, set *Date* to *Timespan → Today* and sort by *Time*: Desk keeps both for that person. A host who opened *Reservations* before 1.3.1 keeps the old sort until they pick *Date* once in the sort button.

   After each press, the service writes the next *Booked* booking of every table at the store on the till's table record (*Retail Floor Place* `held_from` and `held_to`, in the site's time, never the guest). It writes only where the booking changed, and clears it when the table has none. The till's floor then shows each booked table as *Booked*, with its time, from the start of that day (the site's calendar) until the booking ends, and the table still opens (POS build `2.1.0.697` or later). Three cases show correctly at the next press anywhere in the store: a booking that ends with no press, a booking moved to another table in the list, and the day you update.

   A booking's date and time are in the store's time. Where the store's Warehouse has a *Time Zone*, the service reads them in it (S55 1.3.0). The app manages the store's table reservations: reserve a table with a reservation, because the next press clears a reservation typed manually on the table.
6. **Seat** opens the party's check at its table: the table must not be booked for someone else within the party's stay, and must have no open check (unless the store's row allows a second). The check carries the party's size, the booking's number as its reference (`source_ref`) and label, and *deposit on file* when the booking names a deposit's sale; it has no server until the first till writes to it, and it opens in the register's default service mode, which a till can change until the first dish goes to the kitchen.

   **If the party ordered from a phone first** ([Guest ordering](guest_ordering.md)), its table has a check already. When it is the table's only one, a phone opened it in the last half hour, nobody is paying it and no other booking has it, the first press asks the host whether it is this party's, and the second keeps it. (At a store that lets a table take a second check, **Seat** opens one beside it.) The service reads the check with `check_get`; it has no right to change one, so its answer tells the host to put the number of guests right at a till. The reservation reads **Seated** with the check's number.
7. **No-show** marks it a no-show and writes the store's deposit rule on it; **Cancel booking** frees the table. Before you remove the app, pay or close every check it opened. The uninstall takes the app's user too, or leaves it switched off if a check still names it.

### Waiting list

8. The host adds a walk-in: the party, a name and phone, the wait quoted. Setting **Table ready** sends the guest an SMS through the retailer's **Notification** (on *PP FOH Waitlist Entry*, *Value Change* on *Status*, the condition `doc.status == "Table ready" and doc.phone`, channel *SMS*, the receiver *by document field* `phone`; **SMS Settings** set to the retailer's provider). **Seat**, with a table chosen, opens its check as for a booking.

### A deposit

9. The cashier takes the deposit at the till as the guest's advance (*Customers*, *Take a payment*; by default a guest who owes on account has that settled first and only the rest is the deposit; the cashier can set those bills aside); the host names that sale on the reservation, which shows **Paid on that sale**.

   ⚠ **What was paid on a sale is not always the deposit.** The sale's `paid_amount` is the whole payment; the part that settled no older bill is its *Advance Payment* row, which another record cannot fetch. So the app never calls the amount a deposit, and the check's label says only *deposit on file*. The host tells the cashier: a till does not show the label at a table. The till shows the figure: **Left on file** as it takes the payment (**Paid on account** from release 27.1.0), then **Money on file** on the guest's card.

   **The deposit comes off by itself.** When the table pays, the cashier puts the guest on the sale, the deposit's part *On account* (the cashier needs *take a payment on account*, and the guest a buyer tax registration where the market asks for one) and the rest as usual. iVendNext books a sale on account at once and takes the guest's money on file off it, up to what was put on account. Nobody matches anything in **Payment Reconciliation**. Any sale of the guest's that goes on account takes it, a lunch in between too, so the cashier charges no more than **Money on file** shows. (An order's bill takes only that order's own deposit.) What is put on account beyond it, the guest owes; a guest with no credit limit is refused it.

## What the retailer does

Day to day the host presses the five buttons and the server works the table at the till as before. The app never adds a dish, moves, merges, closes, voids, comps or prints a check, and never takes a payment: those are a person's decisions, at a till.

## Limits

- The guard runs when *Book* and *Seat* are pressed, never on a plain save: a booking changed after *Book* is checked again only when *Book* is pressed again.
- Nothing marks a booking late by itself; the host presses *No-show*.
- At a table the till names a check by the table. It shows the check's label (the booking's number, *deposit on file*) only in the list of a table with two checks, so **Seat**'s answer tells the host to pass a deposit on to the cashier.
- A check moved or merged at a till after *Seat* keeps its first number on the reservation.
- Opening a check needs a connection: nothing here works offline.

## Technical notes

- **One check per press,** even when an answer is lost. Under the store's press stamp, the service checks the table (its bookings, the floor), then writes a fresh key (a UUID) and the exact call on the record, calls `check_open`, and only then lifts the stamp: a stored key always means the checks passed. A press that finds a key sends the same call again: the door returns its first answer for the same key and arguments, and writes nothing twice. A first send the till refuses opened nothing, so its key is cleared; a refused retry keeps its key (its first send may have opened the check); a lost answer keeps it.
- **No guest data leaves.** The guest's fields carry `read_roles` and `write_roles` of *PP FOH Host* and System Manager (the field limit of POS 2.1.0); the app's role is not among them, so the record API leaves them out of every answer to its user. The Desk button sends `name` only. The call that opens the check names no `suggested_customer` and no `server`.
- **The status is the app's.** The reservation's status and the app's fields carry `write_roles` of the app's role and System Manager, so a host cannot set *Booked* without the guard. Once *Booked*, `read_only_depends_on` keeps the slot's fields read-only in the form (it does not stop the list's bulk *Edit* or an API write).
- **No version history.** Neither record type tracks changes: a Version diff would carry a guest's field to anyone who reads the record.
- **One press at a time per store.** *Book* and *Seat* stamp the store's row in the settings with the site's `modified` check while they read the table's bookings, so two hosts never reserve one table twice; a stamp older than a minute has lapsed. Saving a row also saves its settings and re-stamps every row, so the service reads the row again before it says *busy*; two saves in one instant can still ask a host to press again.
- **Refusals in the host's words.** The till's refusals come back by their stable codes; the service names what to fix for `ProfileNotAssignedError` (and the other assignment codes), `TableServiceOffError`, `PermissionError` and `DeviceRequiredError`, and passes on the till's message for any other.

## Adapt it for a retailer

A partner usually adds a booking platform's link (its bookings written as reservations through the record API, the guard pressed by the service), the retailer's SMS provider (SMS Settings, never the app), a reminder Notification before a booking, and the store's deposit words. Start with `ivn new acme_foh --from s55`.
