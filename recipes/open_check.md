# Open a table's order from your app (open check)

A reservations app seats a restaurant's guests, or the guests order from a QR menu at the table or a kiosk. The **open check** door lets your app open the table's running order (the check) and add what the guest chose. Every till of the store sees it at once. When the table pays, iVendNext prices the order with every promotion and tax, and the cashier takes the payment. This recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, building one. It needs POS version 2.1.0.667 or later.

**Reference:** the open check page, [`contracts/pages/open_check.md`](../contracts/pages/open_check.md) (every call, right and refusal), and its contract [`open_check.v1.schema.json`](../contracts/extension_contracts/open_check.v1.schema.json) with its samples. Two kit samples call it: [S55 *Front of house*](../samples/s55_front_of_house/README.md) (reservations and a waiting list that seat a table and open its check) and [S56 *Guest ordering*](../samples/s56_guest_ordering/README.md) (a QR code at the table and a self-order kiosk that add to it).

**The four rules, here.** Your app's code never runs inside the retailer's site: it calls iVendNext's functions through `ivendnext_mpos.api.v1`. **A check has no price:** your app sends what the guest ordered, and the till prices it at payment.

## Before you start (the retailer's administrator)

1. Ticks **Table Service** on the POS Profile of each register that serves tables.
2. Sets up the floor in iVendNext Desk: **Floor Sections** (the terrace, the bar) and their **Floor Places** (Table 12, Seat 3).
3. Gives your app's user the store and **one register at it** on its user record (the store assignment, with that register's POS Profile): `pos_profile` in every call is that register, Table Service must be on there, and the check rings that register's service mode. The user is your app's user, or an integration user made for your app. The install makes your app's user (`<app>@integration.example`, or `@integration.invalid` where an install before POS build 2.1.0.769 made it) when your manifest has an event feed or declares `app_user_rights`. ⛔ Never use a user that has signed in to a till device (refused, `DeviceRequiredError`). With `app_user_rights`, **the install does all of this** under the one consent: a Retail Permission for the app, *Is Device User*, a row for every store on its Table Service register, and any Shift Profile ([package install](../contracts/pages/package_install.md#the-apps-own-user-at-the-till)). The sample apps declare it. An app hosted by CitiXsys gets the user's key from the site after the install or an update. For an app you host, the site shows the key once to the person who installed, and *Generate Keys* on that user makes a new one. **An app that declares no list** leaves the retailer to do it manually, in this order on that user, in Desk: keep **Is Desk User** and tick **Is Device User**, choose a **Shift Profile**, link a **Retail Permission** with only the rights your app asks for, add the one store row with its register, **Save**, then **Generate Keys** (and, for an app hosted by CitiXsys, **Connect again** on the app's record). Without *Is Device User* the save drops the store row and every call is refused *"You are not assigned to this outlet."* Walked with S55 on a demo site: the store row kept through *Generate Keys*, then `floor_status` and `check_open` as the app's user.
4. Grants that user its rights: the rights `app_user_rights` names (`custom_mpos_check_open`, `custom_mpos_check_add`, `custom_mpos_check_read`), or, manually, a **Retail Permission** (group *Open Checks*) linked to it: *open a check* and *see the checks* for a reservations app; *add to a check* as well for guest ordering. Ask for nothing else: moving, merging, closing, sending to the kitchen, voiding and comping are a person's decisions at the till.

## Steps

Every call is `POST /api/method/ivendnext_mpos.api.v1.<name>` with your app's key (`Authorization: token <key>:<secret>`).

1. **Read the floor:** `floor_status(store)` answers the store's sections, its places with their status (*free*, *seated*, *ordered*, *paying*) and its tabs.
2. **Open the check:** `check_open(store, pos_profile, key, place?, label?, covers?, source?, source_ref?, suggested_customer?)`, with a `place` (a table's id) or a `label` (a tab or a pre-order, such as *Order 42*). It answers the check at version 1.
3. **Add the guest's order:** `check_add_lines(check, lines, key)`, each line `{item_code, qty?, uom?, weighed?, options?, note?, seat?, course?}`. A dish's choices go in `options` as `[{"item_code": "OAT-MILK"}]`. iVendNext checks them against the item's choice groups when it adds the line. `seat` is whose dish it is (`"2"`, shown on the till and the kitchen ticket as *Guest 2*) and `course` when it is served, in the retailer's word (*Mains*). A weighed article (from POS version 2.1.0.668) carries its scale reading, `weighed: {source, weight, tare?}`, which counts as a typed weight, so your app's user needs the manual-weight right; each line the check returns says `sold_by_weight`.
4. **Show the guest a price, if you need one:** `check_preview(check)` answers iVendNext's price of the open lines (`rows` and `total`). iVendNext never stores it, and prices the bill again at payment.

Staff send each round to the kitchen from a till (*Send*); your app does not ask for that right.

**The `key` rule.** Each press of your app's button sends a fresh random `key` (a UUID), never one built from an order number or a table. When an answer is lost, send exactly the same request again with the same key: iVendNext answers with its first answer and writes nothing twice. The same key sent for another check, or with other arguments, is refused.

**The `version` rule.** Opening and adding need no version. A call that changes what is already on a check (a right the retailer gives a person, not usually your app) carries the `version` of the check or line you last read; when someone changed it since, it is refused (`CheckChangedError`): read the check again with `check_get`.

## What is refused

- A line with a `rate`, `price`, `amount` or `discount` key, or a `concession_note`.
- Paying, claiming or printing a check (`check_claim`, `check_release`, `check_note_pending`, `check_clear_pending`, `check_break_claim`, `check_print`): a till's only, whatever your app is granted.
- A manager's sign-in sent by your app: *"A manager approves this in person, at a till."*
- A write to a check's records through `/api/resource/…` (`WrittenOutsideDoorError`).
- Opening, adding, moving, merging or splitting while the register's Table Service is off (`TableServiceOffError`); a removal, a close of an empty check and the reads still work.
- A call whose `pos_profile` is not your user's register at that store (`ProfileNotAssignedError`), or from a user with no store assignment there.

## Limits

- Online only: nothing here works offline.
- A weighed article added with no reading is refused at Pay until a till weighs it (from POS version 2.1.0.668, the line carries the reading: step 3). An article that tracks lots or serials takes no reading.
- What your app reads back carries no staff identity, no register and no server's note.
- The door tells one app's user from another, never one guest from another: your app decides which guest may see which check, and each app has a separate user.
