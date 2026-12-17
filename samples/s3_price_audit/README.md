# S3: Price-deviation audit

This sample is a price-deviation audit. After each booked sale, it records every line charged below its price-list rate by more than the retailer's threshold. A store manager reads the findings in Desk. The sample runs as your service outside the retailer's iVendNext, and checks sales after the till books them. Nothing changes at the till, and the app never delays a sale.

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
- **What counts as a deviation:** the check in `outside/service.py`. The service compares each line with that line's list price. It does not check a discount on the whole sale, or an item with no list price.
- **The record types:** `PP PDO Deviation` and `PP PDO Settings` and the *PP PDO Deviations This Month* report in `outside/manifest.json`; `PDO_PREFIX` renames both record types.
- **Many retailers:** `outside/app.py`, `outside/worker.py` and `app.json` serve every retailer that installs it, each at that retailer's threshold.

More: the [event feed recipe](../../recipes/event_feed.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:** the threshold, as the *Price-deviation audit settings* (`PP PDO Settings`) record titled **Default** (a System Manager makes it). The role `PP PDO Integration` needs no read from the retailer's administrator: the install gives it read on POS Invoice and Sales Invoice, the two record types the feed follows. **Needs POS build `2.1.0.691` or later:** on an earlier site, the install gives the feed's user no read right, so the events wait. The service's log names the record type that the site refused to let it read (`ivn logs`).

## Run it

```bash
ivn check
ivn try
```

## Versions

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
