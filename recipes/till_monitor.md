# Till estate monitor

A chain's head office needs to see every till at once: which have sales they have not sent while no one is signed in, which left their day open, and which no one is using, without calling every store. This recipe builds one Desk list of every till across the stores, worked out on a schedule from what the till already records, with an e-mail when sales are at risk. **Reference implementation:** `samples/s71_till_monitor/`.

**Doors it uses:**

- a hosted service that runs on a schedule;
- the record API, read as the app's own user;
- a manifest (a file of data, not code, that adds record types and settings to the retailer's iVendNext) with the app's one record type, a field on Warehouse, list marks, one notification and a feed registration that makes the app's user.

It adds nothing to the till.

**Who meets it:** head office IT every day (it reads the list and gets the e-mails); store managers when one of their tills has sales at risk.

**Who needs a licence** for *Till estate monitor*: the app itself needs none. Its people: a Desk user for head office and managers. The tills it lists need nothing extra. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record type, the roles *PP TEM IT* and *PP TEM Store*, a separate user for the app, and the field *Till alerts go to* on Warehouse.
2. **Give *PP TEM IT*** to the people who watch the tills: each needs a user on the site, with an e-mail address.
3. **On each store**, set *Till alerts go to* to its manager (it takes a role that may change a warehouse, often *Item Manager*; *System Manager* alone meets *Page warehouse not found*), and give store managers *PP TEM Store* with a user permission on their store.
4. **Open *PP TEM Till status*.** The first pass runs within 15 minutes.

## The list

Each *PP TEM Till status* row is one device the till enrolled (the till's own *Retail Device Trust*), named by that device. Every 15 minutes the service reads, side by side, every enrolled device, the tills and their stores, the POS Profiles, the stores' *Till alerts go to*, the POS days still open, the closings still *Queued* or *Failed*, and the site's time zone. It works out each row and writes only the rows that changed:

- **its till:** the till the device holds now (while that till still names the device). Blank when it holds none: the till was freed (*Free up a till* on the till, or *Release Terminal* in Desk) or another device took it;
- **its store:** the store of the till the device holds, else the store of the POS Profile it was enrolled at. Blank when that store is no longer on the site (since 0.3: a device record from another site, or a store since deleted): the row stays, and every store manager sees it until the device is revoked in Desk;
- **its attention**, worst first: *Unsent sales, no contact*; *Day not closed*; *Unsent sales*; *No contact*; *Off*; *OK*. A till checks in every minute while a cashier is signed in and it has a connection; locked (after 15 minutes with no touch), signed out, switched off or with no connection, it does not. So *No contact* (over an hour) never means *down*. Only *Unsent sales, no contact* needs someone now: those sales reach iVendNext when the cashier who took them signs in on that till and presses **Send now** on the till's bar (reconnecting never sends them by itself). A device with no contact for over three days and nothing unsent is *Off* (the till's own stale line);
- **quiet since**, while it has no contact: when it last reached iVendNext. Blank while it is in touch, so a till that keeps checking in is never written again;
- **unsent sales**, whose they are and when they were reported;
- **the day**, when one is open on its till: when it opened, its cashier, and why it is not closed;
- **alerts to:** the store's *Till alerts go to*.

The list is sorted worst first, and its *Status* column names each row's state, blank for *OK* (since 0.3; *Attention* is a filter and on the row's form, so the list keeps room for *Unsent*). A device revoked in the till's own device list loses its row on the next pass.

## Handheld devices

iVendNext Handheld keeps its own device record, *Handheld Device Trust*: the store it was last used at, when it last reached iVendNext, and the drafts and packs it last reported as not yet sent, with when. Once the retailer gives the app's role *Read* on it (Role Permissions Manager: **Add A New Rule** on *Handheld Device Trust*, its row's *Read* ticked and *Only If Creator* unticked), each pass lists every enrolled Handheld as a row of *Kind* **Handheld**, named `HH-` and its device id. A Handheld reports when it starts and when it reconnects, not while it is used, so it is *No contact* only after Handheld's own 14 days. Its unsent work counts once it has reported a count: *Unsent sales* while in touch, *Unsent sales, no contact* past the 14 days, with the e-mail in its own words. It has no POS day and is never *Off*. Without the grant, or on a site without Handheld, the read is refused and the list shows tills only.

![A store manager's Till status list on a demo site, worst first: Status, Unsent, Quiet since, Store, Till and Kind, its Handhelds beside its tills and one device holding a till](../samples/s71_till_monitor/screenshots/02_store_list.png)

## The e-mail

The notification *PP TEM Unsent sales* fires when a row's *Unsent at risk* tick turns on: one e-mail to everyone with *PP TEM IT* and to the row's *Alerts to*, with the till, the store, how many sales are unsent and whose, and since when no one has been signed in. None while it stays at risk, none when the sales are sent. The fix is at the store: the cashier who took the sales signs in on the device, with a connection, and presses **Send now**.

## Limits

- It cannot tell a till that is down from one that is locked, signed out or without a connection: none checks in. A till with no connection reports the sales it takes only once it reconnects.
- A device already at risk when it first shows on the list (at install, or a Handheld when its read is first granted) sends no e-mail; it is on the list.
- A shared device's unsent sales are the last reporter's.
- A day opened late yesterday reads *Day not closed* from midnight (the calendar day, as the daily flash reads it).
- The Desk's own POS screen is not on the list. A Handheld's unsent count is the one it last reported, at its start or reconnect.

## Make it your own

`TEM_PREFIX` carries the app's prefix; `tools/manifest/rename.py` makes your copy. A service desk connector reads *PP TEM Till status* on its own feed registration and opens a ticket when a row turns *Unsent sales, no contact*.
