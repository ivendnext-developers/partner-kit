# S63: Room charge (`pp_rmc`)

This app lets a hotel's restaurant or bar charge a meal to the guest's room. The server types the room and surname on the check, and the till stops a wrong room at Pay. The charge reaches the guest's folio, their bill in the hotel system, within about a minute. A night auditor reads one list of what the app posted, what is waiting and what the hotel system refused.

**Industries:** Hospitality

**When to use it:** any restaurant, bar or room service in a hotel whose hotel system can find a guest and take a charge. It also shows a check that fills a sale detail, and a worker that posts once per sale and keeps no state.

## Start from it

```bash
ivn new acme_rmc --from s63
```

## What to change

- **The hotel system:** copy `service/hotel_mews.py`, add one line to `ADAPTERS` in `service/hotel.py`, and add its name to the *Hotel system* list in `manifest.json`.
- **The rules:** `service/rooms.py` (what the check answers, what one sale owes the folio).
- **The post:** `service/worker.py`. What it reads of a sale is `SALE`, `PAID` and `DETAIL` there, field by field: never open the sale by its name, because the whole record holds the customer's phone, e-mail and address.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.

More: the [recipe](../../recipes/room_charge.md).

**Who needs a licence:** a Desk user for the night auditor; servers need no licence beyond their till. Hotel guests: none.

**The customer sets:** the *Room Charge* mode and its clearing account first (the restaurant docs show how), then one row per store on *PP RMC Settings*: hotel system, connection, charge code, tip code (blank: the charge code) and, if the store offers a charity round-up at Pay, its round-up code (blank: the charge code).

**The app's role needs:** nothing from the retailer's administrator. The install makes *PP RMC Integration* and a separate user for the app. It gives the role read on POS Invoice, which the feed follows, and read on Journal Entry (`role_rights`), where the till books a tip and a charity round-up rung on the Room Charge leg. Give the night auditor the role *Night auditor* (`PP RMC Auditor`). Only the System Manager changes the hotel system's settings, unless the retailer gives that right to someone else.

**Who carries the hosting plan's charge:** the app is free to install. Its one-minute schedule needs a hosting plan. CitiXsys carries that plan's charge for the listed app; you carry it for your copy.

## Run it

Needs POS build `2.1.0.737` or later (release 26.12.0 has it).

```bash
ivn check
ivn try
```

To run the whole flow with no network, start the stand-in hotel system, set `HOTEL_SIM_URL` to its address for the service, and pick *Simulator* on the store's row. Its guests are 412 Smith, 6A Khan and, on the *No Post* list, 518 Jones.

```bash
python3 standin/hotel_api.py
HOTEL_SIM_URL=http://127.0.0.1:8161 python3 service/app.py
```

## Try it at the till

- Open *Sale details*, type **412** and **Smith**, and press Checkout: the Folio is filled.
- Type **412** and **Brown** instead: the Room Charge tile is dimmed, with the reason.
- Take it on Room Charge; within a minute it reads *Posted* on the *Room charges* report (search for *Room charges*).
- Close the till day when you are done.

## Versions

### 0.1.11

- **Posted on is the date on the retailer's iVendNext site.** The service wrote the date of its own clock, which is UTC on a hosted one. A breakfast charge of 30 December in Asia read 29 December, so the day's clearing entry missed it. It is now the date in the site's own time zone when the charge is sent, read from the time the site puts on the app's own record: no new right, and no time zone to set. Charges posted before keep the date they have. East of UTC, those sent in the early hours carry the day before: filter the report for rows whose *Posted on* is earlier than their *Day*, and check that each is in a clearing entry.
- **A posted return says which tip or round-up is still on the guest's bill.** A return takes off neither, by design. The record now names the amounts and, where the till booked them, says what else to undo. To find them, filter *Room charges* on *Posted* with *What the hotel system said* set. When a meal was charged to the wrong room, its tip stayed on that guest's bill and nothing said so.
- The service alone: in a copy, take `service/` and `tests/` again. The manifest is unchanged.

### 0.1.10

- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no sale was judged. The test now reads the settings (the hotel system is not asked), with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a sale is answered has not changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 0.1.9

- **A sale's customer, cashier and items stay on the retailer's site.** Up to 0.1.8 the worker opened every till sale and return of the site whole, before it knew whether a room had paid: the customer's name, tax ID, phone, e-mail and address, the cashier's sign-in name and each item's cost reached the service (it kept none of them). It now asks for named fields only. Of every sale: its number, state, store, date and currency, whether it is a return and of which sale, its tip and round-up, and each payment's mode, amount, type and place in the list. Of a sale that a room may have paid, also *Room*, *Guest*, *Folio* and *Tip*, and no other sale detail.
- **A sale the app may not read, or a field of it, waits, with a note,** and is never taken for a sale with no room charge.
- **Needs POS build `2.1.0.737` or later** (release 26.12.0 has it): an earlier till has no round-up field, and the site refuses a read that names it. On such a site keep 0.1.8.
- No charge, tip, figure or right changes. The hosted service has it on every site, updated or not; the update gives the app's own role a plain name.

### 0.1.8

- **A room charge rung while the store's settings are wrong is no longer lost.** Up to 0.1.7, a charge rung while the store had no row, or while its row named another mode of payment, left no record and never reached the folio, and nothing said so. It is now on the auditor's list as **Waiting**, with why, and goes once by itself when the row is right. A charge stays *Waiting* too when its store's row goes missing, or is saved before its connection is filled in (it turned *Refused*).
- **What is listed.** When the settings do not match the sale: a room was typed, and it was paid on *Room Charge* or another *Custom* tile. A guest who typed a room and then paid by card or in cash is not listed. One who paid on another *Custom* tile, such as a voucher, is: tick **Done**.
- **Before you add a store's row, tick Done on its waiting charges that are already on the folio.** The rest go by themselves within a minute. A charge marked **Done** while it waits is never sent.
- **A row that names a card or cash puts no card payment on a folio.** Up to 0.1.7 it did.
- **A return whose sale has no record here is *Refused*, for the auditor.** Up to 0.1.7 it took the amount off the folio, even when the charge had never reached it.
- **A site slow for a moment no longer lets the check go unanswered.** The read of the settings had 0.9 seconds; it now shares 2.2 seconds with the hotel call.
- All this is in the hosted service, so every site has it, updated or not. The update changes words only (the page, the help of **Done** and of the settings' **Stores**, and the left menu's heading, *Room charge*): the services stay switched on, with no consent asked again.
- **Charges lost earlier are not found again.** To look for one, compare the day's *Room Charge* sales with the *Room charges* report.

### 0.1.7

- A refund goes on a room only when the room paid the sale. On the return of a sale the room did not pay (by card or in cash), and on a refund without its sale, the **Room Charge** tile is dimmed: *Room Charge is only for a sale that went on a room. Pay it back another way.* (without its sale: *To put a Room Charge back on the room, find its sale in Returns.*) The cashier pays it back on another tender the store allows in returns, the card or cash that took it as a rule. A room-charged sale's return is unchanged: Room Charge stays live, and the other tenders are dimmed. Only the hosted service changes: the services stay switched on, with no consent asked again.

### 0.1.6

- A tip with no **Tip code** on the store's row goes on the folio with the charge code, as a round-up with no round-up code does. A chip tip, which the till books from the clearing account, so always reaches the folio, and the folio equals the **Clearing** column to the cent unless a tip is typed in the *Tip* detail (never in iVendNext's books). A typed tip on such a store now reaches the folio too, on the charge code: up to 0.1.5 neither did. The hosted service changes before a site takes the update: from then, stop posting these tips by hand; a charge posted earlier that shows a **Tip** and no tip reference is still yours to post. Only the field's help changed in the manifest: the services stay switched on, with no consent asked again.

### 0.1.5

- A charity round-up the guest adds at Pay with the room (the POS Profile's *Offer a Round-up at Pay*, POS build `2.1.0.737` or later) reaches the folio on its own line, on the store's new **Round-up code** (blank: the charge code). The app reads the leg's *Round-up* journal with its *Tip* journal, in one read. Each charge shows its **Round-up**, and **Clearing** now adds it: the charge, a chip tip and a round-up, which is what the sale put on the clearing account: the day's clearing entry is its total, and the folios match it to the cent when the store names a tip code and no tip is typed in the *Tip* detail. A site still on a package before 0.1.3 (the app's role cannot read the journals) posts neither the chip tip nor the round-up: update the app. A card payer's round-up stays on the card; a return takes off the charge only, and a cancel says what stays booked beside the charge, from what the charge holds. The new fields keep the services switched on: no consent is asked again.

### 0.1.4

- The *Room charges* report has no *Totals* row: it added up only the rows Desk had loaded (20 on builds before 2.1.0.714, up to 2500 after). For the day's clearing entry, filter *Status* Posted, then *Group By* *Posted on* with *Sum* of *Clearing*: the database adds every row. The workspace says the same.
- Desk shows plain names (*Room charges*, *Room charge*, *Posted*, *Waiting*, *Refused*, *Night auditor*) through the manifest's `translations` block: the workspace, its report, its three counts and each charge. The stored names are unchanged: an installed site keeps its records.

### 0.1.3

- A tip the server rings with the till's tip chip on a Room Charge leg reaches the guest's folio once. The app posts the tip on that leg, read from the till's tip journal for the leg, else the *Tip* sale detail, never both. On a split, a card payer's tip stays on the card. Each charge's new **Clearing** figure is what it put on the clearing account (the charge plus a chip tip). The night auditor's day entry is that column summed for the day (*Group By* *Posted on*, *Sum* of *Clearing*). A cancel or a refused return of a chip-tipped sale says the tip stays booked. The app's role gains read on Journal Entry: the update asks the manager's consent again, naming *Rights for its role … on Journal Entry: read*. Until a site takes the update, its sales post the *Tip* detail as 0.1.2 did. **Needs POS build `2.1.0.697` or later** for the tip chip on Room Charge; on an earlier build the *Tip* detail works as before.

### 0.1.2

- The three counts, Posted, Waiting and Refused, sit on the *Room charges* workspace itself, so the night auditor reads them on one page. The *Charges a day* chart is gone; an update leaves the old dashboard listed until the app is uninstalled. **Needs POS build `2.1.0.696` or later:** on an earlier site the page shows no counts.

### 0.1.1

- A charge reads the day it reached the folio (*Posted on*), so a charge that waited overnight reaches the next clearing entry. A cancel and a return of a refused sale say what the clearing account needs.

### 0.1.0

- First version in the kit: the check at Pay, the post to the folio, the auditor's workspace, the Mews adapter and a stand-in hotel system.
