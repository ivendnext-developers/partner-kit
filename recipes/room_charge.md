# Room charge: a meal charged to a hotel guest's room

A room charge lets a hotel guest charge a meal or a drink to their room. The guest signs the bill and says "put it on my room". The till needs one tile for that, and the hotel needs the charge on the guest's bill. This recipe connects the two. It works with any hotel system that can find a guest and take a charge.

**Reference implementation:** `samples/s63_room_charge/`.

**When to use it.** Use it for a restaurant, bar or room service in a hotel whose till is iVendNext and whose hotel system comes from another vendor: Mews, OPERA Cloud, Cloudbeds, a system you built, and others. A hotel with no link needs no app. It uses the tile alone, as the [restaurant docs](https://docs.ivendnext.com/docs/hospitality/charge-a-meal-to-a-room) describe, and the auditor types each charge in manually.

**The four rules, here.** No code runs inside the retailer's iVendNext. The tile is a *Custom* mode of payment that the retailer makes. Your service answers the check at Pay, and reads the event feed after the sale. It writes only to the app's record type. It never changes a price, a total or a payment.

**Who needs a licence** for *Room charge*: the app itself needs none. Its people: a Desk user for the night auditor; servers need no licence beyond their till. Hotel guests: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## How it works

1. The server types **Room** and **Guest** (the surname) on the check's *Sale details*. A tip goes on the till's tip chip at Pay, or, on a POS build before `2.1.0.697`, in the **Tip** detail.
2. At **Checkout**, the check asks the hotel system for that guest. A match answers `allow` and fills the reservation as **Folio**. A room it cannot confirm, or none at all, answers `allow` with the Room Charge tile dimmed and the reason shown, so the guest can still pay by card. The hotel system down with a room typed answers `ask`.
3. The sale books on the *Custom* tile, on a separate clearing account.
4. The worker reads `sale.booked`, `return.booked` and `sale.cancelled` from the event feed, and posts the sale's Room Charge row to the folio (the guest's bill in the hotel system).

**The till books first.** The folio follows within about a minute of the sale booking, or two when the store's worker is busy. Sometimes the till books a charge that the hotel then refuses: the charge waits on the night auditor's list.

## What a post does

Each sale or return gets one **PP RMC Post** row, *named by the invoice*. The worker writes it as *Sending* before it calls the hotel system. A second delivery of the event fails on the name and calls nobody.

| What happened | The row | Why |
|---|---|---|
| The hotel system took it | *Posted*, with a reference per line | |
| The hotel system was down (no connection, a 408, a 429, a 503) | *Waiting*, sent again each pass | nothing reached it |
| It was sent and no clear answer came (no reply, any other 5xx) | *Refused*, for the auditor | it may be on the folio: never sent twice |
| The worker stopped mid-call | *Refused*, for the auditor | the same |
| The store has no row in the settings, its row names another mode of payment, or the row's connection is not filled in | *Waiting*, with why, and sent once the row is right | the till took a room charge the settings do not match |
| The auditor ticked *Done* on a waiting charge | *Refused*, never sent | it was settled by hand |
| The hotel system said no (a guest who left, a blocked folio) | *Refused*, with its sentence | |
| Someone canceled the sale in Desk | *Refused*, reading *Cancelled in Desk* | a posted one also names the folio line to take off |

A **charity round-up** the guest adds at Pay with the room (POS build `2.1.0.737` on, where the POS Profile ticks *Offer a Round-up at Pay*) is a line of its own on the folio, on the store's round-up code. The till books it from the Room Charge payment's clearing account to the round-up account, and the worker reads that payment's *Round-up* journal with its *Tip* one. A card payer's round-up stays on the card.

A **return** posts its Room Charge row as a negative line, on the sale's folio, and posts nothing if it has none. The tip and the round-up stay posted, as the till's own do, and the return's record says so with the amounts: when the room was wrong, somebody must take them off that guest's bill. A return waits while its sale is still *Waiting*. The worker refuses the return, for the auditor, if its sale never reached the folio or has no record.

An **exchange** of a Room Charge sale is refused at the till: the check dims every tender that did not pay the sale, Store Credit with them. Return it and ring it again.

A **return of a sale the room did not pay** (by card or in cash), and a refund without its sale, never goes on a room: the check dims Room Charge alone, and the other tenders the store allows in returns stay live. It names Room Charge only when the till offers it on that refund.

## What the service reads of a sale

The feed names every sale of the site, and most were paid by card or in cash. So the worker first asks how the sale was paid (`SALE` and `PAID` in `service/worker.py`), and asks for its room, guest, folio and tip only when a room may have paid it. It never opens a sale by its name: that brings the customer's phone, e-mail and address, the cashier and every item with it. The site leaves out a field that the app may not read without saying so, so the worker checks that each field came back. If one did not, the sale waits in the feed with a note. It is never taken for a sale with no room charge.

## Steps

1. Make the tile, its account and the till's payment row: the [restaurant docs](https://docs.ivendnext.com/docs/hospitality/charge-a-meal-to-a-room) walk the hotel's accounts person through it.
2. Install the manifest. It adds the details *Room*, *Guest*, *Folio* and *Tip*, the check, the feed, the records and the *Room charges* workspace with its three counts (POS build `2.1.0.696` or later).
3. On **PP RMC Settings**, one row per store: the hotel system, its connection, the charge code, the tip code (blank: the charge code), the round-up code (for a charity round-up at Pay; blank: the charge code) and the mode's name (*Room Charge* unless you named yours differently).
4. Hide the details on themes that are not the hotel's: POS Studio, *Fields*, *Sale details*, *Hide*.

## Add your hotel system

Copy `service/hotel_mews.py` beside it and keep its two calls. Add one line to `ADAPTERS` in `service/hotel.py`, and its name to the *Hotel system* list in `manifest.json`.

| Call | Answers | Raises |
|---|---|---|
| `find(room, guest)` | the reservation's id | `NoGuest` with the sentence the server reads |
| `post(folio, lines, receipt, currency)` | one reference per line | `HotelRefused` · `HotelDown` when nothing reached it · `HotelLost` when it was sent and no answer came |

Read your hotel system's "do not post" flag: some systems do not enforce it on the API. The needs cards name what each vendor asks for.

## Limits

- **The tip** reaches the folio once, on the hotel's tip code, or the charge code when the store's tip code is blank. From POS build `2.1.0.697`, the server rings it on the till's tip chip. The till books it from the clearing account to Tips payable, and the close names it. The worker posts the tip for that payment, read from the payment's tip journal. The worker posts a **Tip** typed in the detail only when no tip was rung on the chip, so the guest is never charged twice. On a split, a card payer's tip stays on the card.
- **The tile is online only,** as the till's Custom tiles are. Offline, the server takes cash or a card, or writes the room on a paper slip for the front desk.
- **The hotel call** is capped at 1.5 seconds, inside the check's 3.
- **One room per sale.** A sale carries one Room and one Guest, and all its Room Charge rows go to that folio. When a table splits across rooms, ring each room as a separate sale.
- **The clearing entry** takes the report by *Posted on*, so a charge that waited overnight is in the next one. *Posted on* is the date on the retailer's site, in its time zone: take it from the time the site puts on your record when you write it (`modified`), never from your server's clock, which is UTC. Its amount is the total of the **Clearing** column: each charge, plus a tip rung on the till's tip chip and a round-up. That is what the till put on the clearing account. A tip typed in the *Tip* detail reaches the folio but was never in iVendNext's books, so it is not in *Clearing*.
- **The guest's surname stays on the sale** as a sale detail, so the auditor can settle a dispute.
- **The Folio detail** carries the room and guest it was found for, such as `R-1001 (412 Smith)`. If staff correct the room after the check, the service looks it up again, and never posts to the first guest.
- **How the service knows a room charge when the settings do not match it:** a room was typed on the sale, and it was paid on *Room Charge* or on another mode of type *Custom*. A card or cash has its own type, so a guest who typed a room and then paid by card is not listed. A guest who typed a room and then paid on another *Custom* tile, such as a voucher, is listed: the auditor ticks *Done*.
- **Before you add a store's row,** tick *Done* on its waiting charges that staff already put on the folio. The rest go by themselves.
- The service does nothing for a sale with no room typed at a store that the settings do not name.
