# S18: Members-only items

This sample is a check before payment. When the cashier presses **Checkout**, the retailer's server prices the sale and asks this service. The service **refuses** a sale that has a members-only item when the customer is not a member, and says why in a sentence that the app writes. It **asks** the cashier for ID when the sale is at or above the retailer's limit. The service allows everything else. A refused sale books nothing.

![A walk-in customer's sale with the members-only item](screenshots/01_walk_in_basket.png)

**Industries:** every industry

## Start from it

```bash
ivn new acme_rule_guard --from s18
```

## What to change

What a partner usually changes:

- **The rules:** one `PP RGD Rule` record for each rule, which the customer writes in Desk: a members-only item, a members-only item group, a member customer group, or *Ask for ID at or above* an amount. The service reads the records that are switched on, and keeps them for a minute.
- **The service's address:** every `host.docker.internal` in `allowed_urls` and the check's `endpoint_url` (`manifest.json`) is a test address; put your service's address there.
- **The answers:** `decide` in `rule.py`, and the sentences it returns.
- **If the service is down:** the sale goes on, and *Sales to review* lists it. A customer who must never sell a members-only item during an outage sets *When the service is down* to refuse on the record. The same setting decides while the app has no key that the site takes: the service answers 403, never a refusal of its own. For an app that CitiXsys hosts, **Test connection** on the check's record then tells the administrator to press **Connect again**. On your own server, correct `IVN_SHOP_KEY`.

More: the [recipe](../../recipes/rule_guard.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the managers who set it up.

**The customer sets:** the rules.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Sell a members-only item to a walk-in customer; the till stops it at Checkout.
- Go back to the basket, choose a member and tap **Checkout** again; the sale goes through.
- Close the till day when you are done.

## Versions

### 1.3.0

- **Without a key, the customer's own setting decides.** Before its key arrived, or when the site refused the key, the service refused every sale itself, so *When the service is down* could not let one go on. It now answers 403, and the site treats that as the service being down. **Test connection** no longer passes there: for an app that CitiXsys hosts, it says to press **Connect again**.
- The app's name is *Members-only items*. The check keeps its own, *Member rule guard*. Manifest 0.4.0.

### 1.2.2

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.2.1

- Desk shows plain names (Members-only and ID rule) through the manifest's `translations` block, so a search for *members-only* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.3.1.

### 1.2.0

- The set-up words say the install switches the feed on and gives the role its reads (POS build `2.1.0.691` or later). The app does what it did.

### 1.1.2

- When the service is down, the sale goes on and *Sales to review* lists it, unless the customer chooses to refuse it.

### 1.1.1

- First version in the kit: a members-only rule checked before payment. The service judges each retailer's sales by that retailer's rule records.
- The service refuses a line quantity that is not a whole number, and no longer refuses an item handed back inside a sale.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
