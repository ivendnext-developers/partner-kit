# S27: Stock alerts and a draft transfer request

This app tells the retailer when a store's stock falls below its reorder level, or when a batch is close to its expiry date. It also makes a **draft** stock transfer request from those alerts, one for each store and day, for a person to check, change and submit. The app never submits anything. iVendNext's automatic reorder submits at once and has no expiry alert. This app is for a retailer who wants a person to check the request first.

**Industries:** every industry

## Start from it

```bash
ivn new acme_stock_alerts --from s27
```

## What to change

What a partner usually changes:

- **The rules:** `alerts.py`: low stock against the reorder row, the expiry window, the lines per store.
- **The settings the customer fills:** the fields of `PP STK Settings` in `manifest.json` (source warehouse, days before expiry, clearance warehouse, stores watched, a user to tell).
- **Who is told:** the notification *PP STK New Alert* in `manifest.json` (the bell; change `channel` to `Email` for e-mail) and the role **PP STK Alerts**.
- **A reminder with no service:** `batch_expiry_package.json` is a second package that e-mails every **Stock Manager** 30 days before a batch expires. Change the days, the role or the channel before you install it.

The app runs once each time you start `run.py`. Start it once a day from any scheduler.

More: the [recipe](../../recipes/stock_alerts.md).

**The customer sets:** the source warehouse, the days before expiry and optionally a clearance warehouse in **PP STK Settings**; the reorder rows on its items (the store, the level, the quantity, the type *Transfer*), with iVendNext's automatic reorder left off; and who has **PP STK Alerts**.

## Run it

```bash
ivn check
ivn try
```

Then, from `service/stk/` in the app you made, with the key of a user that has your app's role ending *Integration* (your prefix, then Integration): `STK_KEY=… STK_SECRET=… python3 run.py --base https://shop.example`. It runs once each time it starts, so start it once a day from any scheduler.

## Try it at the till

- Try installs the lists but does not run the alerts. In Desk, fill in your app's settings record `Default`. It is in the list whose name starts with your prefix and ends in *Settings*; press *New*, and its name fills itself in as `Default`. Set the source warehouse and the days before expiry, and tick *Enabled*. Then give an item a reorder row of type *Transfer* for a store whose stock is below its level.
- On the tried site, make a separate user for yourself, give it your app's role ending *Integration* (your prefix, then Integration) and press *Generate Keys* on it. Then run it once, as [Run it](#run-it) says, with `--base https://<the tried site>`. Your app's alert list (your prefix, ending in *Alert*) shows the low stock. A draft transfer request waits in Desk for a person to submit. Its title is your prefix with its words joined by hyphens, then the store and the day.

## Versions

### 0.2.4

- **A lot's quantity is now the shop's own count.** Before, lot records that move no stock were taken off too (a pick list's, and that of the till's invoice for a sale with something to collect later), so a store read less of a lot than it holds: the near-expiry alert said too few, or did not come, and the draft move was short. The app now asks iVendNext's published call `get_batch_qty`, and its role no longer needs read on *Serial and Batch Bundle* (it keeps read on *Batch*). Replace `service/stk/run.py` first, then the manifest; nothing to set.

### 0.2.3

- *Try it at the till* names the settings record, the alert list and the draft request as your app has them (they start with your prefix), never the sample's `PP` names, which a tried or published app does not have. Words only.

### 0.2.2

- *Try it at the till* names the role as your app has it (your prefix, then Integration), never the sample's name, and points at *Run it* for the command. Words only.

### 0.2.1

- *Run it* gives the command, and *Try it at the till* says Try does not run this part, how to run it against the tried site and what you then see. Words only; no service or rule changes.

### 0.2.0

- The role's rights move into the manifest (`role_rights`). The install makes the role and gives it its reads and its Material Request rights. The retailer makes the integration user and its key, because this app has no event feed and so gets no user from the install. Needs POS build `2.1.0.691` or later. (An earlier note here said that the install makes the app's user. It makes none for an app with no feed.)

### 0.1.0

- First version in the kit: stock alerts and a draft transfer request.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
