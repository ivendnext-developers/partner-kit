# Age-restricted sale check

Alcohol, tobacco, vapes, knives and some medicines may be sold only to customers of a certain age, and the age differs by item and by country. This recipe adds an age check that your service runs outside iVendNext. It uses two extension points together. An extension point is a place where iVendNext calls your service and acts on its answer. At the **scan** of a restricted item, your service shows the cashier the date of birth to compare with the customer's ID. One tap records the check on the sale. At **Pay**, your service refuses a restricted line that the recorded check does not cover. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s37_age_check/` (*Age-restricted sale check*).

**When to use it.** Use it for a rule that the cashier must see at the scan and that must still apply when the sale is paid. A capture on scan guides the cashier, but it cannot stop the till from booking the sale. From POS build `2.1.0.714`, the till also asks about an item that the cashier picks at the sell screen, but only while the till is online. An older till never asks about a picked item, and no till asks about an item on a return. The check before payment is what stops the sale. The scan's answer puts a value on the sale (a sale detail), and that value tells the check what the cashier confirmed.

## Steps

1. **Declare, in your manifest** (`samples/s37_age_check/manifest.json`):
   - **a sale detail** `<PREFIX> ID Checked` (`sale_attributes`). ⛔ Never `required`: a required sale detail stops every sale on every till of the site, and the installer refuses one;
   - a settings record type `<PREFIX> Settings` (the record `Default`): the retailer's hours from UTC (for the date shown) and its *ask for ID if they look under* policy. Give **System Manager** the rights to edit it and your integration role **read only**; name the role `<PREFIX> Integration`, so the install makes it;
   - a whole-number field on Item Group and on Item, *Customers must be at least this old*;
   - a `capture` subscription with `"settings": {"event": "scan", "item_field": "<prefix>_min_age"}`: the till asks your service only about an item that has its age set (a whole number 0 is no value). The retailer adds their restricted groups to the same settings (`"item_groups"`), because a liquor store's catalog is too large for an item field (the filter's field may be set on at most 2000 items);
   - a `check` subscription, at the same address's other route; that one address (one origin) alone in `allowed_urls`;
   - a feed registration, one per app, with no user named: from POS version 2.1.0.667 the install makes a separate user for your app, `<app>@integration.example` (or `@integration.invalid` where an install before POS build 2.1.0.769 made it), and names it, and the retailer's site hands that user's key to your hosted service after the install or an update (*Connect again* only if the site could not reach the app, or a key was lost or changed);
   - a help address on the settings record type (a `documentation` property setter).

2. Choose what happens when your service is down. The sample declares `allow_and_flag` on both services. An outage never stops a retailer from selling, and iVendNext flags each scan or sale that your service could not check on *Sales to review*. A retailer can change the **scan** service to `refuse`. The cashier then cannot add a restricted item that they **scan** while the service is down or the till is offline. An item that the cashier picks at the sell screen while the till is offline still goes on, with no question. At Pay, the check judges that item if the till is online. If the till is offline, the check's down answer applies (the sample flags the sale). Only the check's `refuse` stops every unchecked sale. While the service is down, it stops every sale on its POS Profiles, restricted or not. Offline, the till does not call the check.

3. Check every call with the secret of the route it came in on (`<app>:sub:<key>`; the sample's keys are `scan` and `check`), and refuse a timestamp more than five minutes from yours.

4. **Work out each item's age.** Read the item groups once a minute (`GET /api/resource/Item Group`, `fields` `name`, `lft`, `rgt` and your field, `limit_page_length` 0) and the ages set on the items, with `variant_of` (`GET /api/resource/Item`, `filters` `[["name", "in", [...]]]`). An item's age is the age set on the item when above 0; else its template's (⚠ a variant does not inherit a field its template gained later: iVendNext copies only the fields its *Item Variant Settings* list, so read the template in a second step); else the nearest group above it (itself first) with one: the group whose `lft`/`rgt` contains the item's group, with the largest `lft`. iVendNext gives your role a plain **read on Item Group and Item**.

5. **Answer the scan** (`capture/1`, event `scan`), within the scan's 3 seconds:

   ```json
   {"verdict": "notice",
    "message": "Customers 18 or over. Born on or before 22 Oct 2008. Ask for ID if they look under 25.",
    "sale_attributes": [{"sale_attribute": "PP AGE ID Checked", "attribute_value": "18 or over"}]}
   ```

   The till opens one sheet: your label, your sentence, *"This will be added to ⟨item⟩:"* and the value. The scan sends the item's code, not its name, so the sentence leaves the item to the till's line under it. **Add with these details** adds the item and puts the value on the sale; **Don't add it** adds neither. The date is the retailer's today (UTC plus its hours) that many years back. An item with no age: `{"verdict": "allow"}`, nothing shown.

6. **Ask once a sale.** Remember, per retailer and per the scan's `sale_ref`, the highest age you asked about, and answer `allow` to a later scan of that sale needing that age or less. The till does not tell you what the cashier answered, so a check you remember may have been refused at the sheet: the check at Pay catches that. From POS build `2.1.0.698` the first scan carries the reference the sale's first line will take; an older till sends it empty, so remember nothing for an empty one.

7. **Answer the check** (`check/1`) at Pay. A sale with no line of a positive quantity is a refund: allow, reading nothing. Otherwise read the sale detail `<PREFIX> ID Checked` in `sale_attributes` as a whole age alone (*18 or over*, *18*, *18+*; anything else, a date of birth typed in included, is 0), and find the lines the sale sells whose age is above it. None: allow. Else refuse, naming the highest age needed and its first line by the item's name (`item_name`; cut the name, never what to do, to keep within 140 characters). An age typed alone (*19*) is most likely the age the cashier read on the ID: under the line's age, say to take the line off first, and to enter the line's age only if the ID shows it (a cashier told *enter 18* on an earlier line may have typed that). A band (*18 or over*, *18+*) is what the cashier confirmed: they may see the ID again and enter the higher age.

   | The sale | Answer |
   |---|---|
   | no check recorded | `{"verdict": "refuse", "reason": "Line 2: Glen Moray 12 Year is for customers 18 or over. See their ID, then enter 18 in Sale details, or take it off."}` |
   | a lower band (*18 or over*) | `{"verdict": "refuse", "reason": "Line 3: Mint vape is for customers 21 or over; the sale's ID check says 18. See their ID, then enter 21 in Sale details."}` |
   | a lower age typed (*19*) | `{"verdict": "refuse", "reason": "Line 1: Cabernet Sauvignon 750ml is for 21 or over. The ID check says 19: under 21, take it off; if their ID shows 21 or over, enter 21."}` |

8. **When your service cannot read iVendNext,** answer 503, so that the till applies your down answer. This covers no answer, an error answer (a refused key included), an answer cut short, an answer that is not records, and an item that iVendNext does not return. Never follow a redirect with the key.

9. **Test it.** The sample's tests: each item's age through the tree, the date of birth (the day at the retailer's store, 29 February), the scan's answer, the check's refusals and the recorded check, a return, the remembered asks, each route's secret, one retailer and many, every answer against both contracts; `canaries.py` breaks each guarded rule and expects its test to fail. Then scan a restricted item on a sandbox and press Pay.

### Settings

The retailer's record `Default` of `<PREFIX> Settings`: *Hours from UTC at your store* (4 for Dubai, 3 for Nairobi or Riyadh, 2 for Johannesburg, −6 for Mexico City; a value past ±14 reads 0) and *Ask for ID from anyone who looks under* (such as 25; 0 or blank: *See their ID.*; shown only on an item whose age is lower). On each restricted Item Group, *Customers must be at least this old* (it covers every group below, unless a group below sets a different age; 0 means no age on this group, so the group above applies, and you cannot free a group under a restricted one from the age); on an Item whose age differs from its group's, the same field (on an item with variants, on each variant or on their group). A change reaches the service within a minute. On the scan service (*Age check*), add the restricted groups to its settings as `item_groups`.

![The till's Age check sheet on a demo site: the date of birth to check, and the record 18 or over](../samples/s37_age_check/screenshots/05_till_age_sheet.png)

![Pay refused on a demo site: the vape is for customers 21 or over; the sale's ID check says 18](../samples/s37_age_check/screenshots/06_till_pay_refused.png)

![The settings record Default on a demo site](../samples/s37_age_check/screenshots/02_settings.png)

**What the cashier does.** The cashier scans a restricted item, reads the date of birth on the sheet and checks the customer's ID. Then the cashier taps **Add with these details**, or **Don't add it** when the customer is too young or has no ID. At **Checkout**, a refusal shows *"This sale can't be paid"* and the app's sentence. The cashier checks the ID and types the age in the transaction's **🗒 Sale details**, or takes the item off, and presses **Checkout** again.

## What iVendNext needs from you

| You give | iVendNext checks |
|---|---|
| an **HTTPS** address its server trusts | the address is consented; a private address is refused on a customer's site |
| a settings record type, two fields and a sale detail, by manifest | the installer makes them and removes them at uninstall (the sale detail is kept, switched off, once booked sales name it) |
| a signature check on every call | nothing: the check is yours to do |
| an answer within each subscription's time (the sample: the scan 3 s, the check 4 s) | your declared down answer applies otherwise |

## Technical notes

- **The app collects no personal data:** no date of birth and no ID number. It records only the age band that the cashier confirmed. A retailer who must log more needs a partner's version, and a legal reading of data protection for their business.
- **A notice** reaches POS build 2.0.0.654 and later. An older build refuses it as an unknown answer and applies the scan's down answer: the item goes on, flagged, and the check at Pay still applies.
- You cannot exempt a group that sits under a restricted group (0 means *the group above applies*). Move it out of that group instead.
- **Two ages on one sale:** the till keeps one value per sale detail, merged by name, so a later, lower ask replaces a higher one. That happens when the higher item was the sale's first on a till older than build `2.1.0.698` (no reference to remember) or another running copy of your service answered the second scan. Pay then names the higher age to enter.
- More than one app may answer the scan on one POS Profile. The till asks each app whose items include this one, in turn, and the first app that does not allow the item gives the answer (6 seconds at most for all of them). A POS Profile's checks before payment take 10 seconds together at most (this one takes 4 s).
- The app keeps one time zone, and one age per group, for the whole site. A value for each store is a partner's version (the calls carry the store).
- **After an update of the app,** iVendNext checks that the scan service's settings still name its groups.
- **Offline,** the till does not call you: each down answer applies. The scan's filter travels with the till's start of day.
- **Where the check never runs:** a park to a till, a layaway deposit, an account collection (the check page, *Not in this version*), nor a sale rung in the POS screen of iVendNext Desk.
- **Not in this version:** a manager's override of a refusal, restricted selling hours, and a verified age kept on the customer. The till itself reads the age from the barcode of a US or Canadian driver's license scanned into **Sale details** (POS build `2.1.0.695` or later), so the app needs no ID scanner. Each of the three is a partner's version ([adapt one of our apps](make_it_your_own.md)).
- **Hosting:** the service is the app template's shape, so it serves many retailers through the template's handshake; each retailer's site hands over the two secrets, and the key of the app's user, when it connects after the install or an update (*Connect again* only if the site could not reach the app, or a key was lost or changed). It only answers presses, so on CitiXsys hosting it runs as a function, free once listed because it runs only when called (`app.json` `"runs": "function"`). Until a retailer's user key arrives the service answers 503, so your down answers apply.

### What was proven where

- **On the laptop:** the sample's tests and canaries (its README says how to run them).
- **On a demo site** (2026-10-22, iVendNext POS 2.0.0.659): installed from the App library and set up in the card's order; at the till, the age sheet from the hosted service, a picked vape refused at Pay naming 21, and the payment screen once 21 was entered. Then uninstalled and its data removed.
- **On our test bench** (2026-10-22, the iVendNext POS app at `84185344` (the clone of the POS app that our bench mounts), the engine at `dc65d832`; the service in its one-retailer form, reading iVendNext with a user who has only the app's role and a read on Item Group and Item; the retailer's settings UTC+2, *ask for ID if they look under* 25; a group *Alcohol* at 18 with a whisky in a group below it, *Vapes* at 21, and a knife with the age 18 set on the item, in a group with no age; the scan service naming Alcohol and Vapes), **11 of 11** through the calls the till makes (the scan, the check, the card push, the booking) inside one day that was closed after: the whisky's scan answered with the date of birth and *18 or over*, on the sale's first scan and again once the sale had its reference · the same sale's next whisky not asked again · a vape on that sale asked at 21 · the knife asked by the age set on the item · a plain item, and a whisky picked from a list, calling nobody · Pay on a whisky with no check refused in the app's words, the card push refused, no sale booked · a whisky with *18 or over* allowed and booked with the check on the sale · a whisky and a vape with *18 or over* refused naming the vape and 21 · the same transaction with *21* typed in Sale details allowed and booked · a plain item booked with no check · the calls the till sent match the published contracts. Before the scenario, each read the service makes was made as the app's user and none was refused. The install, the uninstall (the schema as found; the sale detail kept, switched off) and the rights put back were checked too, and no POS day was left open. **In a browser** on that bench: as a System Manager with Item Manager, the settings record (a change saved), the age on an item group and on an item (a change saved); at the till as the cashier (`/pos?frame=terminal`, 1440 wide), a whisky scanned showed the *Age check* sheet and went on with *Add with these details* (*Sale details · 1 recorded*), a vape picked from the catalog went on with no question, Checkout was refused (*"Line 2: PPAGE-VAPE-01 is for customers 21 or over; the sale's ID check says 18. See their ID, then enter 21 in Sale details."*), and with 21 entered in Sale details the payment screen opened; the sale was voided.
