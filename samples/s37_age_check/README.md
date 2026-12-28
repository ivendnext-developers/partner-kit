# S37: Age-restricted sales

This sample is a capture on scan and a check before payment. A retailer who sells alcohol, tobacco, vapes, knives or some medicines must see the customer's ID before they sell them. Each restricted item group (or item) gets a minimum age. When the cashier scans a restricted item, the till shows the latest date of birth that is allowed, and one tap records the check on the sale. At **Pay**, the till refuses a restricted line that the sale's check does not cover, with words that say what to do. The app does not ask for or keep a date of birth or an ID number: the sale records the age band that the cashier confirmed. Since 1.2 it also keeps **selling hours**: a restricted group may be sold only at the hours the retailer sets, by store and by day (a store without the licence: no hours), counted on the store's own clock; outside them the scan refuses the item and Pay refuses the line. The app never judges a refund.

![What an update changes, read before consent (the app's title then): version 1.0.5 to 1.1.0, the new Selling hours list and the role's read on Warehouse](screenshots/01_install.png)

**Industries:** Grocery, Hospitality, Liquor and wine, Pharmacy, Travel retail

## Start from it

```bash
ivn new acme_age_check --from s37
```

## What to change

What a partner usually changes:

- **The words the cashier reads:** `on_scan` and `on_check` in `agecheck.py`.
- **The length of a message:** the till takes at most 140 characters, so keep each sentence within it (`TEXT_MAX`; `plain` cuts a longer one, and `on_check` shortens the item's name first).
- **The settings record:** `hours_from_utc` and `look_under` on `PP AGE Settings` in `manifest.json` (the retailer's hours from UTC; ask for ID from anyone who looks under that age), and its table `PP AGE Selling Hours`.
- **How the hours are judged:** `hours_of`, `open_now` and `closed` in `agecheck.py` (for each day the most specific rows win: the store's for that day, the store's every day, every store's for that day, every store's every day; past midnight counts on the next day); the words in `on_scan_closed` and `on_check_closed`.
- **How long the service waits for a slow site:** `ANSWER_S` in `service/app.py`, in seconds for the scan and the check. Keep each at least 0.8 seconds under that service's `timeout_seconds` in `manifest.json` (a test checks it).
- **The age:** the field *Customers must be at least this old* on Item Group and on Item, in `custom_fields`.
- **The sale detail:** `PP AGE ID Checked` in `sale_attributes`.
- **The service's address:** every `host.docker.internal` in `manifest.json` is a test address; put your service's address there.

More: the [recipe](../../recipes/age_check.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others. Customers: none.

**The customer sets:** the age on each restricted item group (or item), their hours from UTC and the selling hours in the settings record, and the restricted groups on the scan service's settings (`"item_groups": ["Alcohol", "Tobacco"]`).

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- First, in iVendNext Desk, make the *Age check settings* record `Default` with *Hours from UTC at your store* (-5 for New York), so the till counts the store's day, not UTC's. A store with its own *Time Zone* on its Warehouse counts on that instead.
- Then set *Customers must be at least this old* on the wine's item group (21, say), and name that group for the scan: in Desk, *Retail Extension Subscription*, the *Age check* row whose *Partner* is your app, box *Settings for this extension point*. Make it read `{"event": "scan", "item_field": "<prefix>_age_min_age", "item_groups": ["<your group>"]}`, keep the `item_field` that it already has, and save.
- Scan a bottle of wine; the till shows the date of birth to check. Press Add with these details.
- To see the check at *Checkout*, type 19 in *ID checked* under *Sale details* and press *Checkout*: the till refuses the sale and names the wine.
- To see the selling hours, add a row to *Selling hours* on the settings record: the wine's group, no store, no day, *Sell until* an hour before now. Scan the wine: the till refuses it and says when it is sold. A wine that went on before the row was saved is refused at *Checkout* (the service reads the settings again within a minute). Delete the row after.

  ![Selling hours on a demo site: the wine group at one store on Saturday, 08:00 to 22:00](screenshots/03_selling_hours.png)

  ![Outside the hours the scan is refused: "EHW Wine: not sold now. Sold 08:00 to 22:00 today."](screenshots/08_till_not_sold_now.png)

  ![Checkout refused for a line out of hours: "Line 2: Cabernet Sauvignon, 750 ml is not sold now (EHW Wine: 08:00 to 22:00 today). Take it off."](screenshots/09_till_pay_refused_hours.png)
- Close the till day when you are done.

## Versions

### 1.3.2

- **An age set on an item is no longer lost with a right.** When the app's role loses *Read* on Item, iVendNext gives no error: it lists the items without most of their fields. The service took an item with no age field for an item with no age, so a restricted item sold with no ID check and no flag, and **Test connection** passed. A field that does not come back is now a right that is missing (`_asked` in `service/app.py`, with `asked.left_out` in the app template): nothing was judged, so *When the service is down* decides, and **Test connection** fails. An age set on the item group held before too.
- **Selling hours are never judged on another clock without a word.** With *Read* on Warehouse lost, the store's time zone read as *none set*, and the hours counted from UTC. A sale of an item with selling hours now takes the down answer at Checkout, flagged. The age is asked and held as ever. ⚠ A retailer still on manifest 0.2 has no selling hours, and is answered as before.
- With no key, a refused key or a lost right the service answers 403 where it answered 503: the till does the same for both. **Test connection** reads one item with its age, and a store where there are selling hours. The rights to look at: *Read* on Item, Item Group, Warehouse and *Age check settings*.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.3.1

- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no sale was judged. The test now reads the settings, the item groups, and an item that nobody has, with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a sale is answered has not changed.
- One right does not show in the test: a *Read* on Item taken away. The site still lets every app list its items' names.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.3.0

- **A site that is slow for a moment no longer lets a restricted item go on unchecked.** Each read of the site had 0.45 seconds per wait. When a read took longer, the service gave no answer: the till added the item, or took the payment, and flagged it. The service now waits as long as the till's own limit allows: 2.2 of the scan's 3 seconds and 3.2 of the check's 4 (`ANSWER_S`). It makes all its reads side by side, so the slowest read alone sets the wait. A site slower than that still gets the down answer, in time.
- **Selling hours are never judged on another clock.** When a store's time zone could not be read, the service counted the hours from UTC, so it could sell after hours, or refuse in them, with nothing flagged. The age is now asked and held as ever, and a sale with an item that has selling hours takes the down answer at Checkout, flagged, until the zone is read once.
- At Checkout, a retailer with no selling hours never waits for the store's time zone.
- A variant's own age and its template's come in one read, where they took two, one after the other.
- A sale with more than about 160 different items went on unchecked: a site refuses a request line over 4,094 bytes. A long list is now read in parts.
- Run as a container, the service finishes the call in hand when the platform stops it (`STOP_S`, the app template's lines).
- In Desk, the app's left menu is headed *Age-restricted sales*, no longer by the prefix (a line in the manifest's `translations`: the prefix, and the title).
- The app's title is now *Age-restricted sales* (it was *Age-restricted sale check*), and its description names no record type or setting by its code. Manifest 0.4.0. The two services, the feed registration and the rights are unchanged, so an update asks for no new consent.

### 1.2.0

- **Selling hours.** The settings record gains a table, *Selling hours*: an item group (it covers the groups below it), a store (blank: every store), a day (blank: every day), *Sell from* and *Sell until*. Outside them the scan refuses the item and Pay refuses every line out of hours at once, before any age. For each day the most specific rows win, the nearest group first (a store's or a group's own Sunday row leaves the chain's hours on the other days). A row with no times is not sold that day (a store without the licence); a window past midnight counts on the next day. The scan asks about an item with an age or in a group named on the scan service: give a group with hours and no age a place in `item_groups` too. Manifest 0.3.0.
- **The store's own clock.** The hours and the date of birth count on the store's time zone (the **Time Zone** field on its Warehouse), else the settings' hours from UTC as before. The role gains read on Warehouse (`role_rights`); a retailer still on 0.2 is answered on the hours from UTC.
- The two services and the feed registration are unchanged, so an update keeps both services on and consented (a test freezes them).
- Manifest 0.3.1, words only: *Hours from UTC at your store* and *Selling hours* name the **Time Zone** field on the store's Warehouse, and the description says an item added from the till's catalog is asked at the scan like a scanned one (as from POS build 2.1.0.714; the check at Pay still catches a line nobody was asked about). The services, the feed registration and the package are unchanged.

### 1.1.9

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.1.8

- Manifest 0.2.4: the description no longer says an item picked from a list has no recorded check (the till asks its age too). The service is unchanged.

### 1.1.7

- *Try it at the till* names the screen for the scan's item groups (*Retail Extension Subscription*, the app's *Age check* row, *Settings for this extension point*) and the whole settings line it should have. Its last step types 19 in *ID checked* and presses *Checkout*, where the till refuses the sale and names the item. The old step picked an item from the list, which asks the age too, so nobody could do that step.
- The tests check the refusal's facts (the item, its line, the age needed, the age typed), not its sentence, so you can change the words in `agecheck.py` and the tests stay green. The service and the manifest are unchanged.

### 1.1.6

- The age box at the scan no longer starts with the item's code (*BDR-001-PT: customers 21 or over …*): it reads *Customers 21 or over. Born on or before …*, and the till names the item right under it (*This will be added to House IPA / Pint:*). The service changes; the manifest is unchanged.

### 1.1.5

- *Try it at the till* starts with the *Age check settings* record `Default` and the store's hours from UTC: without it the till counts the day in UTC, so in an American evening it showed a date of birth one day late. The service and the manifest are unchanged.

### 1.1.4

- Desk shows plain names (Age check settings, ID checked) through the manifest's `translations` block, so a search for *age check* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.3.

### 1.1.3

- At Pay, when the age typed in *Sale details* is under the item's age (*19* for a wine at 21), the till refuses it with *under 21, take it off; if their ID shows 21 or over, enter 21*, no longer with *enter 21* alone. Every refusal names the item by its name, not its code. The service changes; the manifest is unchanged. *Try it at the till* starts with the age on the item group.

### 1.1.2

- Manifest 0.2.2: the scan waits 3 seconds and the check at Pay 4, as the App library copy does (a hosted function can be slow on its first call after a period with no calls). The service is unchanged.

### 1.1.1

- The settings field reads *Hours from UTC at your store*, and the manifest says store where it said shop. Manifest 0.2.1. The recipe says more than one app may answer the scan on a POS Profile, in turn.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.0

- First version in the kit: the date of birth to check at the scan, recorded on the sale, and Pay refused without it.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
