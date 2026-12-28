# Duty-free allowance

An airport store sells only to passengers, and only up to what customs lets each passenger carry: so much spirits, so many cigarettes. This recipe adds both checks from outside, through the check before payment (an extension point that asks your service about a sale when the cashier presses **Checkout**). The cashier scans the boarding pass into the sale's **Sale details**. When the cashier presses **Checkout**, your service reads the pass: is it a boarding pass, from this airport, for today's flight? Then it adds up each limited item group on this sale and on what the passenger already bought for the same flight. It is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s36_duty_free/` (*Duty-free allowance*).

**When to use it.** A sale needs a document the customer shows (a boarding pass, a ticket, a permit), and what it allows depends on what that customer bought before. If you only need the value recorded on the sale, a sale detail alone does it (a manifest's `sale_attributes`), with no service.

**Who needs a licence** for *Duty-free allowance*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Declare, in your manifest** (`samples/s36_duty_free/manifest.json`):
   - **a sale detail** `<PREFIX> Boarding Pass` (`sale_attributes`). ⛔ Never `required`: a required sale detail stops every sale on every till of the site, city stores too, and the installer refuses one. The check's POS Profiles decide where a pass is needed;
   - a settings record type `<PREFIX> Settings` (the record `Default`, and one titled as a POS Profile for a store that differs, such as an arrivals store): the retailer's airports, *departing* or *arriving*, the airport's hours from UTC, and whether earlier sales count. Give **System Manager** the rights to edit it and your integration role **read only**; name the role `<PREFIX> Integration`, so the install makes it;
   - **two fields on Item Group**, the allowance and the word it is counted in, and **one on Item**, how much one stock unit counts (0.75 for a 75 cl bottle, 200 for a carton of cigarettes). A group's allowance covers every group below it, so a retailer sets it once on *Spirits*;
   - one `check` subscription at your service's address, and that address alone in `allowed_urls`;
   - a feed registration, one per app, with no user named. From POS version 2.1.0.667 the install makes a separate user for your app, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it), and names it. The retailer's site then hands that user's key to your hosted service after the install or an update. (Use *Connect again* only if the site could not reach the app, or a key was lost or changed.)
   - a help address on the settings record type (a `documentation` property setter).

2. **Choose the down answer:** what happens when your service is down. The sample declares `allow_and_flag`: an outage never stops an airport store selling, and the sale is flagged on *Sales to review*. A retailer whose customs rules forbid selling unchecked changes its subscription to `refuse`.

3. **Check every call with the check's secret** (`<app>:sub:<key>`; the sample's key is `allowance`), and refuse a timestamp more than five minutes from yours.

4. **Answer the simple cases first,** before you read anything. A sale with no line of a positive quantity is a refund: allow. A sale with no `<PREFIX> Boarding Pass` in `sale_attributes`: refuse, *"Scan the customer's boarding pass into Sale details, then try again."*

5. **Read the pass.** IATA's bar-coded boarding pass starts with `M` and the number of legs (1 to 4). Then come the passenger's name (20 characters) and one more character. Each leg is then 37 fixed characters:
   - the booking reference (7), from (3), to (3), the airline (3) and the flight (5);
   - the day of the year (3), the cabin (1), the seat (4), the check-in number (5) and the status (1);
   - the size of the leg's variable part, in two hex digits. Step over that part to reach the next leg.

   ⚠ The till keeps **140 characters** of a sale detail, so it cuts a phone's pass that carries its security part. Read every leg that fits whole. The first leg always fits.

6. **Judge the pass** against the retailer's settings. Read the records with your integration user's key (`GET /api/resource/<PREFIX> Settings`, `fields` `["*"]`) and keep them for a minute. Take the one titled as the sale's `pos_profile`, else `Default`. With neither, use any airport, departures and UTC.

   | The pass | Answer |
   |---|---|
   | not readable as above | `{"verdict": "refuse", "reason": "The boarding pass could not be read. Scan it again into Sale details."}` |
   | no leg leaves from one of the retailer's airports (an arrivals store: arrives at one) | `{"verdict": "refuse", "reason": "This boarding pass is for a flight from LHR. This store sells to passengers departing DXB."}` |
   | no such leg is dated the airport's today or tomorrow (an arrivals store: today or the two days before, since a pass carries the day its flight leaves and a long flight arrives up to two days later) | `{"verdict": "refuse", "reason": "This boarding pass is for a flight on another day. Ask for the pass for today's flight."}` (an arrivals store: *"…Ask for the pass of the flight the customer just arrived on."*) |

   The airport's day is UTC plus the retailer's hours from UTC; compare days of the year, so a flight on 1 January is tomorrow on 31 December.

7. **Add up the allowance.** Read the item groups once a minute (`GET /api/resource/Item Group`, `fields` `name`, `lft`, `rgt` and your two fields, `limit_page_length` 0): a line's group falls under every group whose `lft` and `rgt` contain the line group's `lft` and `rgt`. If no line of the sale falls under a group with an allowance, allow. Otherwise read, at the same time:
   - the sale's items (`GET /api/resource/Item`, `filters` `[["name","in",codes]]`, `fields` `name`, `stock_uom` and your measure). Convert a line rung in another unit with the item's units, in one more read of the same list: `fields` `name`, `uoms.uom as unit` and `uoms.conversion_factor as holds` (a row for each unit). ⛔ Never read an item's own record (`GET /api/resource/Item/<code>`) for it: that brings the item's cost, its suppliers and customers' own codes to your service;
   - what the passenger already bought: the lines of the submitted POS Invoices on this passenger's pass, in one read. `GET /api/resource/POS Invoice` with `fields` `name`, `transaction_mode`, `custom_pos_recall_reference`, `custom_deliver_against`, `return_against` and `items.name as line_name`, `items.item_code as line_item_code`, `items.item_group as line_item_group`, `items.stock_qty as line_stock_qty`; `filters` `[["POS Invoice Sale Attribute","sale_attribute","=","<PREFIX> Boarding Pass"], ["POS Invoice Sale Attribute","attribute_value","like","<the passenger, below>"], ["docstatus","=",1]]`; `limit_page_length` 0. ⛔ **Send this read's parameters as JSON in the request's body, never in its address:** the pass names a person, and web servers keep addresses in their logs. The site reads the body in place of the address (each parameter as text, with `Content-Type: application/json`). Check that each row carries `line_name`: a body lost on the way is answered with names of any sales. The site's own front (a web firewall or a content network the retailer puts before it) must pass the body of a GET; the fronts of four of iVendNext's demo sites were measured, and do.

   **Which passes are the same passenger.** Match the name (20 characters) and the first leg's booking, airports, airline, flight and day (24 characters). Match the check-in number too (5 characters): it tells apart two passengers of one name on one booking. Leave the number of legs, the character after the name, the cabin and the seat open, and what follows the number, because a pass printed again changes them: `M_<name>_<booking to day>_____<check-in number>%`, where `_` is any one character. Write a `%`, `_` or `\` in the pass as `\%`, `\_`, `\\`.

   **An order counts once.** One till order is several submitted documents with the same goods:

   | At the till | What it books | What to count |
   |---|---|---|
   | goods paid for now and collected later, or an order or a layaway plan handed over | a second document in mode `Delivery`; `custom_deliver_against` names the first | the first alone; the `Delivery` only when the first is not on this pass (it was placed with no pass) |
   | an order changed (its goods, or its date alone) | a new document in mode `Order`; `custom_pos_recall_reference` names the order it replaces, which stays submitted | the new one alone |
   | goods brought back, or an order canceled | a document with negative quantities; `return_against` names the order or the sale, never the `Delivery` | take it off; leave it out when it names a replaced order (the change kept only what was left) |
   | a change about to be saved | nothing yet: the till asks your check about the changed order, and the old one still stands | from release 27.1.0 the question names the old one (`changes_order`): leave it out, with what was returned on it. On release 26.12.0 `sale_ref` starts with `foc-` and names nothing: read the names of the customer's open orders (mode `Order`, `is_return` 0, `status` neither `Closed` nor `Cancelled`; the customer in the body too): the change is about one of them. Leave out each one on this pass in turn, but not one that a `Delivery` names; and try once with nothing left out when one is not on this pass. The change must fit every time, so with two open orders a fair one can be refused |
   | an exchange, asked about its new goods | nothing yet: its return is booked after the answer | from release 27.1.0 the question carries what comes back (`exchange_of`: the original `invoice` and its `lines`, quantities below zero). Add those lines only when `invoice` is one of the documents you just read on this pass: a bottle from another trip makes no room on this one. For goods handed over later, `invoice` is the hand-over (mode `Delivery`), so look for it before you leave the hand-overs out of the count. Once the return is booked, the question carries none and the return is among the documents. On release 26.12.0 nothing says that goods are coming back |
   | a quotation | a document in mode `Quotation` | nothing |

   The sample's `dutyfree.py` `counted` does this. An order that the back office delivers with a Delivery Note has no second till document.

   Each line counts its stock quantity times the item's measure (blank: 1). Judge only the groups that the lines of this sale fall under, so an earlier sale alone never refuses this one: `{"verdict": "refuse", "reason": "Spirits: 4.5 litres on this boarding pass; the allowance is 4. Take some off the sale."}`. Else allow.

   Your manifest's `role_rights` give your role a plain **read on Item Group, Item and POS Invoice**, and your user must have no User Permissions, or the earlier sales are only partly seen and a passenger can buy past the allowance.

8. **When you cannot read iVendNext,** say so the right way. Answer 503 in these cases, so the till applies your down answer:
   - iVendNext gives no answer, or an error other than 401 or 403;
   - the answer is cut short, or is not records;
   - iVendNext does not return an item that is on the sale.

   When the site has not handed over your key yet, or iVendNext refuses it (401 or 403), answer 403, to the test call too, and never a `refuse` of your own: the retailer's *When the service is down* decides ([the rule for every check](rule_guard.md), step 4). Still refuse a sale with no boarding pass: that is a real answer, and it needs no read. Never follow a redirect with the key.

9. **Test it.** The sample's tests: the pass (one leg, several, cut short, not a pass), the airport and the day (the airport's local day, the new year), the tree and each allowance, the earlier sales and returns, the check's secret, one retailer and many, every answer against the contract; `canaries.py` breaks each guarded rule and expects its test to fail. Then scan a pass into *Sale details* on a sandbox and press **Checkout**.

### Settings

The retailer's record `Default` of `<PREFIX> Settings`: *This store's airports* (three-letter codes, separated by spaces or commas; blank: any airport; a word that is not a code is kept, so every pass is refused naming it and the typo shows at once), *This store sells to passengers* (*departing*: a flight dated today or tomorrow; *arriving*: today or the two days before), *Hours from UTC at the airport* (4 for Dubai, 3 for Riyadh; a value past ±14 reads 0), and *Count the passenger's earlier sales on the same boarding pass* (on). `Default` is for every till; a record titled as a POS Profile is for the tills of that profile, such as an arrivals store's. On each Item Group, *Duty-free allowance per passenger* (0: no limit) and *Allowance counted in*; on each Item, *Counts toward the duty-free allowance as*. A change reaches the service within a minute.

![The boarding pass in Sale details on a demo site's till](../samples/s36_duty_free/screenshots/07_till_sale_details.png)

**What the cashier does.** The cashier taps **🗒 Sale details** on the sale and scans the boarding pass into its field (a keyboard scanner types it in), then presses **Checkout**. One sale holds one pass: passengers who shop together are one sale each. The field shows on every till of the site, but only the tills whose POS Profiles the check serves need it. A refusal shows *"This sale can't be paid"* and the app's sentence, then goes back to the sale. The cashier scans the right pass, or takes some items off, and tries again.

![A sale over the allowance refused on a demo site: Spirits: 4.5 litres on this boarding pass; the allowance is 4](../samples/s36_duty_free/screenshots/09_till_over_allowance.png)

![The settings record Default on a demo site: JFK, departing, 4 hours behind UTC](../samples/s36_duty_free/screenshots/03_settings.png)

## What iVendNext needs from you

| You give | iVendNext checks |
|---|---|
| an **HTTPS** address its server trusts | the address is consented; a private address is refused on a customer's site |
| a settings record type, three fields and a sale detail, by manifest | the installer makes them and removes them at uninstall (the sale detail is kept, switched off, because booked sales name it) |
| a signature check on every call | nothing (yours to do) |
| an answer within the subscription's time (the sample: 5 s) | your declared down answer applies otherwise |

## Technical notes

- **Offline,** the till does not call you: the down answer applies, and the sale is flagged when it syncs.
- **Earlier sales are counted at the check:** two sales on one pass checked at the same moment at two tills each see the other as not yet made. A count, not a lock. Sales at another retailer, on another site, or not yet submitted are not counted.
- **An exchange on release 26.12.0** is asked about its new goods before its return is booked, and the question does not say that goods are coming back. So an exchange can be refused for a passenger at the allowance. The way round there: return the items first, then ring the new ones as a new sale with the same pass. From release 27.1.0 a fair swap goes through. On both, the pass must be in **Sale details** again, on the exchange. On 26.12.0 the cashier scans it. From 27.1.0 **Sale details** opens with the first sale's values: the cashier saves them, or scans again when the flight changed or the first sale was made at another store. An exchange rung without its original sale is one question with both kinds of line: what comes back is taken off whichever flight it was bought for, so ask for the receipt.
- **Passenger categories** (transit, crew, airport staff) and their tax are not judged: tax is money, and no extension point sets it.
- **Summer time:** the hours from UTC are the retailer's to change when the airport's clock changes.
- **A departing flight delayed past midnight** is refused after midnight as another day's: the pass carries the day it was due to leave. Nothing in this version lets that sale through.
- **A connecting passenger's pass** with two legs: on most real passes the first leg's data fills the till's 140 characters, so the second leg is not read. The cashier asks for the pass of the flight that leaves here.
- **Where the check runs:** online, every sale the till takes payment for: a parked sale when a till pays it, and a layaway plan or an order at placement, before its deposit, and again when an order's change is saved. An account collection and a gift card's balance paid out in cash are not checked. With the check on, a sale booked anywhere but the till (the POS screen of iVendNext Desk, the API) is refused (the check page, section 7); a Sales Invoice made in Desk is not checked.
- **A cold start:** on CitiXsys hosting the first Checkout after a quiet spell starts the function; past the check's time the down answer applies, flagged.
- **Hosting:** the service has the app template's shape, so it serves many retailers through the template's handshake. Each retailer's site hands over the check's secret, and the key of the app's user, when it connects after the install or an update. (Use *Connect again* only if the site could not reach the app, or a key was lost or changed.) It only answers presses, so on CitiXsys hosting it runs as a function, free once listed because it runs only when called (`app.json` `"runs": "function"`). Until a retailer's user key arrives the service answers 403, so your down answer applies.

### What was proven where

- **On the laptop:** the sample's tests and canaries (its README says how to run them).
- **On a demo site** (2026-10-22, iVendNext POS 2.0.0.658): installed from the App library and set up in the card's order; at the till, no pass, over the allowance and another airport refused, and a sale within the allowance opened the payment screen, against the hosted service. Then uninstalled, its data removed and its key withdrawn.
- **On our test bench** (2026-10-22, the iVendNext POS app at `84185344` (the clone of the POS app that our bench mounts), the engine at `dc65d832`; the service in its one-retailer form, reading iVendNext with a user who has only the app's role and a read on Item Group, Item and POS Invoice; the retailer's settings DXB, departing, UTC+4; a group *Spirits* allowed 4 litres, with a 1-litre whisky in a group below it and a 75 cl vodka), **12 of 12, twice**, through the till's calls inside one day that was closed after: a sale with no pass refused in the app's words, the card push refused, no sale booked · a pass for a flight from London refused, naming LHR and DXB · a pass dated three days ago refused as another day · a passenger's 2 whiskies and 2 vodkas (3.5 litres) allowed and booked with the pass on the sale · that passenger's next sale of 1 whisky refused at 4.5 litres (the booked sale found by its pass and counted live) · an item of no limited group allowed and booked · another passenger's 3.75 litres allowed · the service received the pass whole, as the sale detail, with each line's item group. Before the scenario, each read the service makes was made as the app's user and none was refused. The install, the uninstall (the schema as found; the sale detail kept, switched off) and the rights put back were checked too, and no POS day was left open. **In a browser** on that bench, as a System Manager with Item Manager: the settings record and the allowance on the item group opened as set, and an item's measure changed and saved; at the till as a cashier: 5 bottles of the whisky and no pass refused, the pass typed into *Sale details*, 5 litres refused, 4 litres allowed to the payment screen (the sale voided, nothing paid). **The library copy rehearsed** on a new site with developer mode off: check, install, update, export and uninstall, reinstall, each without error; the site as found after the uninstall; the reinstall made the app's role. **Not run on the bench:** an arrivals store, a pass with two legs, a line in another unit, many retailers (each in the laptop tests).
- **Release 27.1.0's two facts** (`exchange_of`, `changes_order`; version 1.3.0 of the sample): in the laptop tests, written from the published contract and the POS app's code.
- **On our test bench** (2026-12-22, iVendNext POS development; version 1.1.5 of the sample, then 1.2.0 on the same records): 33 kinds of sale rung through the till's own calls (paid later, ordered, changed up, down and by its date, canceled, brought back, another seat, another passenger, another flight, rung offline), then asked about: version 1.1.5 counted 20 of them wrong, version 1.2.0 none. Six changes asked about before they were saved: version 1.1.5 refused the four that fit the allowance; version 1.2.0 allowed them and still refused the two that do not.
