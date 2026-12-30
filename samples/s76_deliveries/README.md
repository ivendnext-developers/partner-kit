# S76: Customer deliveries (`pp_dlv`)

This app books each delivery into a window the vans can still take, while the customer waits at the till. Then it puts each driver's stops on their phone and keeps proof at the door: who took the goods, a signature or a photo, and what came back.

## The slot at the till

The planner writes each store's **delivery windows**: the hours, how many deliveries on each weekday, and until when they can be booked. At iVendNext POS the cashier presses **Delivery slot**, sees the days and the places left, and taps a window. It is held for two hours. The till's own sheet says which day to set in **Order & delivery**, and **Apply** puts the slot on the sale as the sale detail *Booked delivery*: *Thu 24 Dec, 09:00 to 13:00 · DS-00412*.

- **The last place goes to one till.** The service writes the slot first, then counts the lower numbers of that window and day. The site gives its numbers out one at a time, so no lock is needed.
- **One pass every 15 minutes ties each slot to its paid sale or order.** An order keeps one place however often it changes. A slot nobody paid for is freed, and so is one whose goods were returned or are collected.
- **The planner has two lists:** *Tomorrow's delivery slots*, with each customer's name, phone and town, and *Delivery slots to look at*: a delivery sold with no slot, one the cashier forgot to plan, one planned for another day, a window with more than it takes. Both name the till sale, which the store needs to find it and make its delivery note. To move a delivery, they change its **Day**.
- **The customer's details stay on the retailer's site.** The service makes a slot without its sale, then sets the sale with `bulk_update`, which answers only what failed; the site itself fetches the name, phone and town onto the slot.
- A slot has no workflow: its state (*Held*, *Booked*, *No slot*, *Freed*) is the service's own finding, and what a person decides is a field.

## The driver's stops

The day's run is planned on iVendNext's own *Delivery Trip*: its stops are the day's delivery notes in the order the van goes, with its driver and its vehicle.

A driver is a **Limited user**: a named person who opens app pages on their own phone and never the Desk. They sign in on the retailer's site as themselves and land on **`/delivery`**, *Today's deliveries*. The page lists their own submitted trips leaving today, stop by stop: the customer, the address, the hours booked, a phone to call and the items. At each stop the driver records one of three outcomes:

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

**When to use it:** a chain delivers bulky or ordered goods with its own vans, and wants the cashier to promise only a day and hours the vans can still take, each driver's stops in order on a phone, a signature or photo for every delivery, and the goods that came back booked, instead of a paper diary and delivery notes signed at the door.

## Start from it

```bash
ivn new acme_deliveries --from s76
```

## What to change

What a partner usually changes:

- **The slots' rules:** `slots.py`: which windows a store offers (`windows_for`), how many places a day has (`places`), until when (`can_book`), which deliveries need a slot (`needs_slot`) and the reasons to look at one (`why_of`).
- **The proofs' rules:** `dlv.py`: the outcomes and reasons (`OUTCOMES`, `REASONS`), what each one needs (`check`), and what a proof holds (`proof_of`).
- **The pages:** the cashier's `service/slot.html`, `slot.js` and `slot.css`; the driver's `page.html`, `page.js` and `page.css`: the fields at the door, the photo's size.
- **The steps:** the proof's workflow in `manifest.json` (a second step for a damaged item, a credit note). See *A workflow the retailer can change*, below.
- **The names:** the record types in `manifest.json`; `DLV_PREFIX` names them for the service.

More: the [recipe](../../recipes/deliveries.md).

**Who needs a licence:** a Limited user for a driver with no Desk, till or handheld login (from release 27.1.0; before it, a Desk user); a Desk user for the planner and the manager. Customers: none.

**The customer sets, in this order:**

1. Install the app. The consent given at the install switches its pages **Today's deliveries** and **Delivery slot** on.
2. A **Vehicle** for each van: its plate, make and model, and the other details Desk asks for. A Vehicle is made by a **Fleet Manager**; with System Manager alone, a new Vehicle answers *Page vehicle not found*.
3. A login for each driver: a **User** with **Is Limited User** ticked and the role **PP DLV Driver** and nothing else, so they never reach the Desk. Then a **Driver** record with **User** set to that login. One login a driver: a second phone signing in ends the first one's session.
4. The role **PP DLV Planner** for whoever plans the runs and books back returns, with **Stock User** and **Delivery User**: Delivery User reads the driver and the vehicle on a trip (with Stock User alone, picking the driver answers *Cannot Fetch Values*), Stock User books the return. If they plan for one store only, a User Permission on their store with **Applicable For** *PP DLV Proof* (left on every document type, it also bars them from the company record, and a return answers *Not permitted*).
5. Each day, a **Delivery Trip** per van: its driver, its vehicle, today's departure time and the delivery notes as stops (**Get stops from** fills them), then submit it. Drivers open `/delivery` on the retailer's site, on their own phone: signing in takes them there. A Desk user with the role opens it there too, or from `/app/partner-page` in Desk.

For the slots at the till:

6. The planner makes a **Delivery window** for each of a store's windows (*Every store* for one depot that delivers for the whole chain), and a **Changed delivery day** with 0 for a holiday. With no window the app is the driver's page and the proofs alone.
7. **Delivery slot** is on the tills from the install on release 27.1.0. On release 26.12.0, or when the app was installed there: in **POS Studio**, under **Apps**, tick it in the stores' till theme and save. A theme that came with the till cannot be changed: **Save as a new theme** first, then **Apply to…** for the POS Profiles.
8. To print the slot, tick **Print on the receipt** on *Booked delivery* in **Sale Attribute**: this app's manifest does not ask for it, and before release 27.1.0 no manifest can.
9. On a **Fulfillment Plan** a courier carries, tick **Goes without a delivery slot**, or each parcel is listed as sold with none.

What the app's role may do, and no more:

- on the record types the app adds, read, write and create the proofs and the slots, read the windows and the changed days (`permissions` in `manifest.json`), and take the proof's *Delivered* and *Came back* steps. Those steps carry a condition only the service's own write meets, so nobody is offered them under **Actions**;
- from `role_rights`, read Driver, Delivery Trip, Delivery Note, System Settings (the site's time zone), POS Invoice, Fulfillment Plan and Retail Layaway Plan. It names every field it reads of a sale, with no customer, address or price among them.

It never changes a sale, a delivery note or a trip and moves no stock. It reads each stop's customer, address and phone to show the driver, and keeps on the proof only the customer, the name of the person who took the goods, the signature and the photo.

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

## Try it at the till

- As the planner, make a **Delivery window** for one store that takes 1 on each day.
- On release 26.12.0, or when the app was installed there, switch **Delivery slot** on in the till theme. Open that store's till, scan an item and press the key. On a tablet it may be under **More**.
- Tap the window, then **Apply**: *Sale details* shows *Booked delivery* with the day, the hours and the slot's number.
- Press the key on a second till: that window reads *Full*.
- Set the day in **Order & delivery** and take the payment. After the next pass the slot names the sale and its customer.

## A workflow the retailer can change

Slots have none. The proof's workflow is the retailer's to add steps to: a check of the goods before *Booked back*, a filing step after it. The service moves a proof only from its own states (`OWN` in `dlv.py`); at any other it refuses a driver's correction before it writes anything. *Refused and not delivered* goes by the outcome and a hidden finished mark (`finished_as`), not by a state's name, so goods waiting at the retailer's own step stay listed. A step of the retailer's goes after *To book back* or after *Delivered*, never before them: the driver's page takes those. On release 26.12.0 an update of this app that changes the workflow writes over it; from 27.1.0 the retailer's stays.

## What it does not do

- It books no return and makes no credit note: the store does, from the delivery note.
- It plans no route: the trip's stops are in the order the planner puts them. A window counts deliveries, not kilometres or cubic metres.
- It holds up no sale: a delivery sold with no slot goes through, and is on the planner's list within about 15 minutes.
- It changes no day on the sale: once a planner moves a slot, the vans follow the slot.
- It has no key on the phone till, which places no app keys, and needs a connection.
- It tracks no van on a map and sends the customer no message.
- It leaves the trip's own status at *Scheduled*: the proofs under the trip show how far the run has got.
- A driver sees only today's trips (the site's own date); a trip that leaves after midnight is the next day's.

## Make it your own

The app's prefix is a setting (`DLV_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A copy moves no records: proofs and slots kept under the old prefix stay with it. The sale detail *Booked delivery* has no prefix, because the receipt prints its stored name on release 26.12.0. A site that already has one of that name refuses the install, and iVendNext can neither rename a sale detail nor delete one a sale has used, so the name is one a retailer is unlikely to have made: keep it that way if you change it.

## The release it needs

The driver's own address and **Is Limited User** come with iVendNext release 27.1.0 (January 2027). On a release before it the app installs the same, `/delivery` is not there, and the driver needs a Desk login and opens the page from `/app/partner-page`. The slots work on both. From 27.1.0 the till also tells the page the day the cashier has planned, so it opens on that day; and a paid delivery the customer comes to collect frees its place.

## Versions

### 0.3.0

- **Delivery slots booked at the till:** three record types (*Delivery window*, *Changed delivery day*, *Delivery slot*), a page on a till key, a sale detail, two reports, one tick on Fulfillment Plan and a pass every 15 minutes. The app's role gains Read on POS Invoice, Fulfillment Plan and Retail Layaway Plan, so an update asks for consent once. With no window the pass stops at its first read, and nothing else changes but one optional sale detail at the till.
- **The retailer may add steps to the proof's workflow.** With a step before *Booked back*, the goods dropped off *Refused and not delivered*, and a driver's correction was half saved while the page said iVendNext did not answer.
- The app's own steps are offered to nobody: an administrator could take *Delivered* by hand on goods that never arrived.
- The driver sees the hours booked, and a phone from the slot when the delivery note has none. A stop the store has taken over shows what was kept, with no **Save**; the items wrap on a narrow phone; the bar *not sent yet* shows only when a send has failed.
- The proof shows the driver's name and the signature as a picture.
- The app is now called *Customer deliveries*; its id, record types and addresses stay.

### 0.2.0

- A stop's address reads on its own lines, with no `<br>` in it.
- The page is easier at the door: the address opens the phone's own maps app, a stop kept with no signal goes by itself when the signal is back, a photo shows before it is saved, a saved stop says so when opened again, and each stop lists its items (*4 × Dining chair*).
- The driver is a Limited user: they sign in on their own phone, land on `/delivery` and never open the Desk. An install of 0.1.0 made the driver's role with Desk access: after the update, untick *Desk Access* on the role **PP DLV Driver**, then tick *Is Limited User* on each driver.

### 0.1.0

- First version in the kit: the driver's page (their own trips of today, stop by stop), proof at the door (who took it, a signature or a photo, the lines that came back), one proof per stop with a workflow to *Booked back*, read only by the planner, under each delivery note and trip, and two reports.
