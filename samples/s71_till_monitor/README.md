# S71: Till estate monitor (`pp_tem`)

This app puts every iVendNext POS till in every store on one iVendNext Desk list, worst first. Head office sees which tills have sales they have not sent while no one is signed in, which left their day open, and which no one has used, and gets an e-mail when sales are at risk. Each store's manager gets the same e-mail for their own store's tills.

The till already records, for each device it enrolled, when the device last reached iVendNext, how many sales it last reported as not yet sent, and the till it is using. A till checks in every minute while a cashier is signed in and it has a connection; locked (it locks after 15 minutes with no touch), signed out, switched off or with no connection, it does not. So *no contact* never means *down*: it means no one has been signed in, active and connected on it. The till's own device list shows one store, to that store's device administrator. This app's service reads every store's devices every 15 minutes and writes one **PP TEM Till status** row per device:

| Attention | When |
|---|---|
| **Unsent sales, no contact** | no contact for over an hour, and its last report has sales not yet sent: they reach iVendNext only when the cashier who took them signs in on it and presses **Send now** on the till's bar (the e-mail goes) |
| **Day not closed** | its day opened before today is not closed (with why: still open, or its closing queued or failed) |
| **Unsent sales** | in touch, and its last report has sales not yet sent |
| **No contact** | no contact for over an hour: locked, signed out, switched off or with no connection, up to three days |
| **Off** | no contact for over three days (the till's own stale line) and nothing unsent: a device no one uses any more (revoke it in the till's own device list) |
| **OK** | in touch |

A row clears itself on the next pass. There is nothing to press. The list's **Status** column names each row's state, blank for *OK* (a record type takes at most five marks); *Attention* is a filter and on the row's form.

**Till** names the till the device holds now. It is blank when the device holds none: the till was freed (*Free up a till* on the till, or *Release Terminal* in Desk) or another device took it. **Store** is blank when the device was last used at a store the site no longer has (a device record that came from another site, or a store since deleted): the row stays, and every store manager with *PP TEM Store* sees it too, until the device is revoked in Desk.

**iVendNext Handheld's devices** are on the list too (since 0.2), as rows of *Kind* **Handheld**, once the retailer gives the app's role Read on Handheld's own device record. A Handheld reports when it starts and when it reconnects, not while it is used, so it is *No contact* only after Handheld's own 14 days with none. Its unsent drafts and packs count once it has reported a count: *Unsent sales* while in touch, *Unsent sales, no contact* (the e-mail goes) past the 14 days. A Handheld has no POS day and is never *Off*.

![A store manager's Till status list on a demo site, worst first: Status, Unsent, Quiet since, Store, Till and Kind, its Handhelds beside its tills and one device holding a till](screenshots/02_store_list.png)

**Industries:** every industry

**When to use it:** a retailer with more than a few stores wants head office to see every till at once, and to follow up sales a till has not sent before they are lost.

## Start from it

```bash
ivn new acme_tills --from s71
```

## What to change

What a partner usually changes:

- **The rules:** `tem.assess` (an hour for no contact, three days for off, the order of the six states), and `tem.assess_handhelds` for Handheld's devices (its 14 days).
- **Who gets the e-mail:** the notification in `manifest.json` (the role *PP TEM IT* and each store's *Till alerts go to*).
- **A service desk:** a partner's connector follows *PP TEM Till status* on its own feed registration and opens a ticket when a row turns *Unsent sales, no contact*.
- **The names:** the record type in `manifest.json`; `TEM_PREFIX` names it for the service.

More: the [recipe](../../recipes/till_monitor.md).

**Who needs a licence:** a Desk user for head office and managers. The tills it lists need nothing extra.

**The customer sets, in this order:**

1. The role **PP TEM IT** for the head-office people who watch the tills. Each receives every e-mail.
2. On each store's warehouse, **Till alerts go to**: the store's manager. Blank: the store's e-mails go to IT only. If a warehouse shows *Page warehouse not found* or opens read-only, it takes the role that may change warehouses on the site, often **Item Manager**: **System Manager** alone does not open one.
3. The role **PP TEM Store** for store managers, with a user permission on their own store, so the list shows them only their store's tills.
4. If you use iVendNext Handheld: in **Role Permissions Manager**, choose **Handheld Device Trust**, press **Add A New Rule**, pick **PP TEM Integration** and press **Add**. The new row comes with *Read* and *Export* ticked: leave them, and leave *Only If Creator* unticked. Without it the list shows tills only.

   ![Role Permissions Manager on a demo site: Handheld Device Trust's rule for the app's integration role, Read ticked, Only If Creator unticked](screenshots/01_handheld_grant.png)
5. Open **PP TEM Till status** in Desk. The first pass runs within 15 minutes of install, then every 15 minutes.

What the app's role may do, and no more:

- on the record type the app adds, read, write, create and delete the rows (`permissions` in `manifest.json`);
- from `role_rights`, read the till's device records (Retail Device Trust), POS Terminal (its store and the device it names), POS Profile, Warehouse, POS Opening Entry, POS Closing Entry and System Settings (the site's time zone);
- with the retailer's grant in step 4, read Handheld's device records (Handheld Device Trust).

It cannot revoke, trust or enrol a device: it has read and nothing else on the till's records. *PP TEM IT* and *PP TEM Store* read the rows and may pick a store or a till in the list's filters (select on Warehouse and POS Terminal). The app reads no customer, no sale and no amount, and posts nothing.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s71_till_monitor/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s71_till_monitor/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Take a sale on a till with no connection, then connect it again: the till's bar shows the sale waiting to send. Do not press **Send now**; lock the till (or sign out) and leave it.
- Within a quarter of an hour after an hour with no contact, its row reads *Unsent sales, no contact* and *PP TEM IT* has an e-mail.
- Sign in and press **Send now**: the sale is sent, and the next pass sets the row back to *OK*.

## What it does not do

- It cannot tell a till that is down from one that is locked, signed out or without a connection: none checks in. The e-mail goes only when that leaves sales unsent.
- A till with no connection reports the sales it takes only once it reconnects: while a store's line is down, its tills read *No contact* with the count of their last report.
- A device that had sales at risk when the app was installed is on the list but sends no e-mail: an e-mail goes when a row turns at risk.
- A device shared by two cashiers reports the last reporter's unsent sales (the till's own field says so): the row names who reported them, and there may be more.
- A day opened late yesterday, or a 24-hour store's overnight day, reads *Day not closed* from midnight until it closes: the calendar-day rule of the *Daily flash report*.
- A device with unsent sales stays on the list until they are sent, or until it is revoked in the till's device list.
- A Handheld's count of unsent work is the one it last reported, when it started or reconnected: it is not live.
- A till on the Desk's own POS screen records no contact: the *Daily flash report* names its day if it is left open.
- It reports no till's app version: the till does not record one.
- An e-mail goes to the retailer's own users only: a service desk's own address is added to the notification in Desk by the retailer.

## Make it your own

The app's prefix is a setting (`TEM_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. The rows are worked out again on every pass, so a copy moves no records.

## Versions

### 0.3.1

- **The list's columns in the order a person reads them:** *Status*, *Unsent*, *Quiet since*, *Store*, *Till*, then *Kind*. Desk adds an *ID* column last and its right-hand area covers the last columns at 1440 pixels: on 0.3.0 *Unsent* was still cut there (the walk of the update on a 26.12.0 site). *Kind* stays a filter. The order reaches a new install: an update keeps a site's earlier column order (it does not reorder an app's own fields).

### 0.3.0

- **A device at a store the site no longer has** is listed with *Store* blank, seen by every store manager: the site refused its row on every pass (each pass now reads every store, not only those with someone named). The e-mail's subject leaves the store out when there is none.
- **The list:** *Attention* left the columns (it stays a filter and on the row's form): the *Status* column's mark already names every state but *OK*, whose *Status* is blank, so *Unsent* and the device's name have room at 1440 pixels.
- **Words:** *Till* says why it may be blank (the till was freed); the row's *Unsent at risk* and *Till alerts go to* on Warehouse name a Handheld's unsent work too.

### 0.2.0

- **Handheld devices on the list:** iVendNext Handheld's enrolled devices, from Handheld's own device record, as rows of *Kind* Handheld, on Handheld's own 14-day line, their unsent drafts and packs counted once reported, with their own e-mail words. The retailer gives the app's role Read on Handheld Device Trust; without it, or on a site without Handheld, the list shows tills only. The rows gain *Kind* (Till or Handheld). A retailer still on 0.1 meets the same answers: the pass lists Handhelds only on a site that has the new field.

### 0.1.0

- First version in the kit: one row per enrolled till device, worked out every 15 minutes (unsent sales with no contact, day not closed, unsent sales, no contact, off), only changed rows written, the store's person on the row, and one e-mail when sales are at risk.
