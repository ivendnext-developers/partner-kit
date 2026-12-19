# S76: Store deliveries (`pp_dlv`)

This app puts each driver's stops on their phone and keeps proof at the door: who took the goods, a signature or a photo, and what came back. The day's run is planned on iVendNext's own *Delivery Trip*: its stops are the day's delivery notes in the order the van goes, with its driver and its vehicle.

A driver is a **Limited user**: a named person who opens app pages on their own phone and never the Desk. They sign in on the retailer's site as themselves and land on **`/delivery`**, *Today's deliveries*. The page lists their own submitted trips leaving today, stop by stop: the customer, the address, a phone to call and the items. At each stop the driver records one of three outcomes:

| Outcome | What the driver records | The proof's state |
|---|---|---|
| **Delivered** | who took the goods, and a signature, a photo or both | *Delivered* |
| **Refused in part** | who took the rest, a signature or a photo, how many of each line came back, and why | *To book back* |
| **Not delivered** | why (nobody home, wrong address and others) | *To book back*, every line |

![The driver's page on a demo site (release 26.12.0, the library copy): two stops in the van's order, each with its address and items](screenshots/01_list.png)

![Refused in part: who took the goods, the signature, one soundbar came back, why and a note](screenshots/02_refused.png)

With no signal at the door, the proof is kept on the phone. It goes when the signal is back, or with **Send again**. Tapping the address opens the phone's own maps app.

Each stop gets one **PP DLV Proof**, the app's own record. It holds the outcome, the person who took the goods, the store the delivery note goes out from, the driver, the time, and the signature and photo as private files. Only the planner role and System Manager read it, and a planner limited to their store by a User Permission sees only that store's proofs; a driver records through the page and never opens the records. When goods came back, the store books the return from the delivery note in Desk the usual way and the planner takes **Booked back** on the proof.

![A proof To book back in Desk, with Actions open on Booked back (the library copy's names)](screenshots/03_booked_back.png) The proofs show under each delivery note and each trip (*Connections*), and two reports list them: *Refused and not delivered* (the proofs to book back) and *Deliveries by day*.

**Industries:** Electronics and phones, Hardware and DIY, Grocery, Distribution and warehousing

**When to use it:** a chain delivers bulky or ordered goods from its stores with its own vans and wants each driver's stops in order on a phone, a signature or photo for every delivery, and the goods that came back booked, instead of paper delivery notes signed at the door.

## Start from it

```bash
ivn new acme_deliveries --from s76
```

## What to change

What a partner usually changes:

- **The rules:** `dlv.py`: the outcomes and reasons (`OUTCOMES`, `REASONS`), what each one needs (`check`), and what a proof holds (`proof_of`).
- **The page:** `service/page.html`, `page.js` and `page.css`: the fields at the door, the photo's size.
- **The steps:** the proof's workflow in `manifest.json` (a second step for a damaged item, a credit note).
- **The names:** the record types in `manifest.json`; `DLV_PREFIX` names them for the service.

Delivery slots booked at the sale come later as a version of this app, with a record type of their own beside these.

More: the [recipe](../../recipes/deliveries.md).

**Who needs a licence:** a Limited user for a driver with no Desk, till or handheld login (from release 27.1.0; before it, a Desk user); a Desk user for the planner and the manager. Customers: none.

**The customer sets, in this order:**

1. Install the app, then on its page **Today's deliveries** (*Retail Extension Subscription*) tick the consent and **Enabled**: the kit's install leaves it switched off. (The App library's install records the consent and switches it on.)
2. A **Vehicle** for each van: its plate, make and model, and the other details Desk asks for. A Vehicle is made by a **Fleet Manager**; with System Manager alone, a new Vehicle answers *Page vehicle not found*.
3. A login for each driver: a **User** with **Is Limited User** ticked and the role **PP DLV Driver** and nothing else, so they never reach the Desk. Then a **Driver** record with **User** set to that login. One login a driver: a second phone signing in ends the first one's session.
4. The role **PP DLV Planner** for whoever plans the runs and books back returns, with **Stock User** and **Delivery User**: Delivery User reads the driver and the vehicle on a trip (with Stock User alone, picking the driver answers *Cannot Fetch Values*), Stock User books the return. If they plan for one store only, a User Permission on their store with **Applicable For** *PP DLV Proof* (left on every document type, it also bars them from the company record, and a return answers *Not permitted*).
5. Each day, a **Delivery Trip** per van: its driver, its vehicle, today's departure time and the delivery notes as stops (**Get stops from** fills them), then submit it. Drivers open `/delivery` on the retailer's site, on their own phone: signing in takes them there. A Desk user with the role opens it there too, or from `/app/partner-page` in Desk.

What the app's role may do, and no more:

- on the record types the app adds, read, write and create the proofs (`permissions` in `manifest.json`), and take the *Delivered* and *To book back* steps. Those steps carry no condition, so a user who holds every role (the site's Administrator) is offered them under **Actions** too; tell the customer to leave them;
- from `role_rights`, read Driver, Delivery Trip, Delivery Note and System Settings (the site's time zone).

It never changes a delivery note or a trip and moves no stock. It reads each stop's customer, address and phone to show the driver, and keeps on the proof only the customer, the name of the person who took the goods, the signature and the photo.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s76_deliveries/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s76_deliveries/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Make a Vehicle, a user with **Is Limited User** ticked and the role **PP DLV Driver**, and a Driver with that user as **User**.
- Submit two delivery notes, then a Delivery Trip leaving today with both as stops and your driver.
- Sign in as the driver, on a phone: **Today's deliveries** opens at `/delivery` with the two stops, in order.
- Record the first as **Delivered** with a signature, the second as **Refused in part**.
- As the planner, open *Refused and not delivered*, book the return from the delivery note, and take **Booked back**.

## What it does not do

- It books no return and makes no credit note: the store does, from the delivery note.
- It plans no route: the trip's stops are in the order the planner puts them.
- It tracks no van on a map and sends the customer no message.
- It leaves the trip's own status at *Scheduled*: the proofs under the trip show how far the run has got.
- A driver sees only today's trips (the site's own date); a trip that leaves after midnight is the next day's.

## Make it your own

The app's prefix is a setting (`DLV_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A copy moves no records: proofs kept under the old prefix stay with it.

## The release it needs

The driver's own address and **Is Limited User** come with iVendNext release 27.1.0 (January 2027). On a release before it the app installs the same, `/delivery` is not there, and the driver needs a Desk login and opens the page from `/app/partner-page`.

## Versions

### 0.2.0

- A stop's address reads on its own lines, with no `<br>` in it.
- The page is easier at the door: the address opens the phone's own maps app, a stop kept with no signal goes by itself when the signal is back, a photo shows before it is saved, a saved stop says so when opened again, and each stop lists its items (*4 × Dining chair*).
- The driver is a Limited user: they sign in on their own phone, land on `/delivery` and never open the Desk. An install of 0.1.0 made the driver's role with Desk access: after the update, untick *Desk Access* on the role **PP DLV Driver**, then tick *Is Limited User* on each driver.

### 0.1.0

- First version in the kit: the driver's page (their own trips of today, stop by stop), proof at the door (who took it, a signature or a photo, the lines that came back), one proof per stop with a workflow to *Booked back*, read only by the planner, under each delivery note and trip, and two reports.
