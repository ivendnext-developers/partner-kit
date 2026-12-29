# S3: Below list price

This sample finds what was sold below list price. After each booked sale, it records every line charged below its price-list rate by more than the retailer's threshold. A store manager reads the findings in Desk. The sample runs as your service outside the retailer's iVendNext, and checks sales after the till books them. Nothing changes at the till, and the app never delays a sale.

![A sale with two offers: the case 20% off, the charger 3% off, the cable at list price](screenshots/01_till_sale_with_offers.png)

**What is in it:** a service that runs on your server, and one list (deviation).

**Industries:** Fashion and footwear, Thrift and resale

**When to use it:** you want an after-the-sale check on prices, discounts or anything else a booked sale carries.

## Start from it

```bash
ivn new acme_audit --from s3
```

## What to change

What a partner usually changes:

- **The default threshold:** `DEFAULT_THRESHOLD` in `outside/service.py` (10 percent). The service uses it when the retailer has made no settings record. When you run the service alone, `PP_THRESHOLD` sets it.
- **What counts as a deviation:** the check in `outside/service.py`. The service compares each line with that line's list price, and a price typed at the till with the list price it replaced (`list_price`): the till writes the typed price as the line's own list price and keeps the real one in `custom_mpos_list_rate`. It does not check a discount on the whole sale, or an item with no list price.
- **What it reads of a sale:** `HEAD` and `LINE` in `outside/service.py`, field by field. A field your rule needs is added there. Never open the sale by its name: the whole record holds the customer's phone, e-mail and address, and each item's cost.
- **What counts once:** `judged_before` in `outside/service.py`. A till order is judged when it is placed. Its hand-over at the till, a line of its invoice and a line of a changed order are not judged again while the item's price is still the order's. A price that head office changes on the invoice is a second price, and is recorded. Two limits: an order changed to more units at the same low price keeps its first record, with the first quantity; and an order placed before the app was connected is not recorded, nor its invoice at the same price.
- **The record types:** `PP PDO Deviation` and `PP PDO Settings` and the *PP PDO Deviations This Month* report in `outside/manifest.json`; `PDO_PREFIX` renames both record types.
- **Many retailers:** `outside/app.py`, `outside/worker.py` and `app.json` serve every retailer that installs it, each at that retailer's threshold.

More: the [event feed recipe](../../recipes/event_feed.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:** the threshold, as the *Below list price settings* (`PP PDO Settings`) record titled **Default** (a System Manager makes it). The role `PP PDO Integration` needs no read from the retailer's administrator: the install gives it read on POS Invoice and Sales Invoice, the two record types the feed follows. **Needs POS build `3.0.0.791` or later** (release 26.12.0): an earlier site lacks the field that keeps a typed price's list price, or gives the feed's user no read right, so the events wait. The service's log names the record type that the site refused to let it read (`ivn logs`).

## Run it

```bash
ivn check
ivn try
```

## Versions

### 1.3.0

- **A price typed at the till is recorded.** The till writes a typed price as the line's list price, so the service compared it with itself: 70 typed over 80 was never recorded, and 75 typed, then marked down to 60, was judged against 75. It now reads the list price that the till keeps beside a typed price, and records that one as the list price. (The Desk POS screen keeps no list price beside a changed one, so a price changed there is still not recorded.) A price typed above the list and marked down to more than the list is no longer recorded.
- Only a till sale's line has that field (from release 26.12.0), so a Sales Invoice is judged as before. No new right, no change of the manifest: the change is the service's. In a copy, take `outside/service.py` again.

### 1.2.0

- **The customer, the cashier and an item's cost stay on the retailer's site.** Up to 1.1.4 the service opened every booked sale, return and invoice whole: the customer's name, tax ID, phone, e-mail and address, the cashier's sign-in name and each item's cost reached it (it kept none of them). It now asks for the fields it uses by name: of a sale its number, state, date, till profile, mode, whether it is a return and the order it replaces; of a line its id, item, quantity, list price, price charged and pricing rules, and on an invoice its Sales Order and whether it is the day's roll-up. For a low line that comes from a till order, also that order's Sales Order number, items and prices.
- **One low price on a till order is recorded once, on the order.** Up to 1.1.4 it was recorded again at the hand-over, on the invoice and for each change of the order. A price that head office changes on the invoice is still recorded. What an earlier version recorded twice stays in the list.
- **A price or a sale the app may not read leaves the sale for later,** as before; the check now reads the site's own answer to the named fields. A sale that the site hides from the app's user waits too.
- The app has a new name: it was *Price-deviation audit*. Its id, its address and its record types stay. Manifest 0.4.0 changes words only.

### 1.1.4

- An app made from S3 now runs its audit when hosted. A host loads the app's service as `service.app`, so the app's `service` folder hid S3's `service.py`, and the part never loaded (*module 'service' has no attribute 'DEFAULT_THRESHOLD'*). New app now loads each part with that part's modules first. S3 is unchanged. For an app made before this change, press *Add a sample* with S3 again, or make the app again, to get the service that runs the audit when hosted.

### 1.1.3

- Desk shows plain names (Price deviation, Price deviations this month) through the manifest's `translations` block, so a search for *price deviation* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.3.2.

### 1.1.2

- The deviations list and its report open largest first (the record type sorts by *Below list*, manifest 0.3.1); before, Desk's sort read *Date* and the report opened in date order.

### 1.1.1

- Its two record types give a guide address, so an app with it can be listed for every retailer.

### 1.1.0

- We host it on a schedule as a function, paid per call, instead of an always-on container.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.0.0

- First version in the kit: every line sold below list by more than a threshold, as an audit.
- It serves many retailers, each at that retailer's threshold.
