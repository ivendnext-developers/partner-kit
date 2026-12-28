# S42: Glasses and lenses (`pp_opt`)

This is the worked sample for an optical store: eye tests, lab orders and one rule at the till. The retailer keeps **prescriptions** and **lab orders** as records in Desk, with a workflow, a lab job sheet and a report, **Lab orders to chase**. When the cashier presses Checkout, a check refuses a lens line when the customer has no prescription of that kind in date, in words that the cashier reads. The check asks your service for only two fields of the prescription: its kind and **Valid until**.

![What the install will change, read before you consent](screenshots/01_install.png)

**Industries:** Optical

**When to use it:** a store keeps a record about its customers that decides whether some items may be sold, and the till must apply the rule while the record's contents stay in the retailer's iVendNext.

## Start from it

```bash
ivn new acme_optical --from s42
```

## What to change

What a partner usually changes:

- **The records:** the prescription fields that a country needs, or the order fields that a lab needs, in the record types in `manifest.json` (`PP OPT Prescription`, `PP OPT Lab Order`).
- **The rule:** `optical.py`, for example a prescription that only warns, or a contact lens fitting that must be newer than a year.
- **The lab:** the order's workflow (*Ordered, Sent to lab, Ready to collect, Collected*) in `manifest.json`. Its steps are the retailer's to change too: [how](../../recipes/optical_prescriptions.md#when-the-retailer-changes-the-steps).
- **The time:** `BUDGET` in `service/app.py`, 3 seconds for every read of one check together. Keep it at least a second under the check's `timeout_seconds`.
- **The mark:** `pp_opt_needs` on Item Group and Item (*Sold against a prescription*).
- **Your service's address:** `allowed_urls` in `manifest.json` names the sample's test address; write your service's address. `OPT_PREFIX` names the records for the service.

More: the [recipe](../../recipes/optical_prescriptions.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:** **Hours from UTC** in the settings record **Default** (the retailer's local day decides whether a prescription is in date), the mark on their lens item groups, the stores whose check is on, and the roles **Optometrist** (`PP OPT Optometrist`) and **Sales User** for staff. Whoever chooses a lab needs a role that can see suppliers. To link the till sale on a lab order (its **Sale**), give **Optometrist** *Select* on **POS Invoice** in Role Permissions Manager: without it, *Sale* offers no sale and the order saves without one. Never enter a prescription on a walk-in customer: every walk-in sale would pass. A prescription is health-related personal data.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- First, in iVendNext Desk, open the item group of your prescription lenses and set *Sold against a prescription* to *Spectacles*: until a group has the mark, the till sells its lenses to anyone.
- Sell a lens from that group to a customer with no valid prescription; the till stops it when you press **Checkout**.
- In Desk, enter the customer's prescription, then try again.
- Close the till day when you are done.

## Versions

### 1.2.1

- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no sale was judged. The test now reads the settings, the item groups, and an item's mark and the prescriptions of a customer, both of which nobody has, with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a sale is answered has not changed.
- One right does not show in the test: a *Read* on Item taken away. The site still lets every app list its items' names.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.2.0

- The app's name is **Glasses and lenses** (it was *Optical prescriptions and lab orders*), and Desk shows the role as **Optometrist**. The record types, the prefix and the addresses are unchanged.
- A site that is slow for a moment no longer lets a lens be sold unchecked. Each read of iVendNext had 0.45 seconds, up to four steps one after another; one that took longer gave the down answer, and the sale went on, flagged. The reads now go out side by side, in two steps at most, and share 3 seconds, so a slow one can use what the others leave. When iVendNext does not answer in that time, the down answer goes out as before; the cashier then waits those 3 seconds at each sale, where it was half a second.
- An item's name, its own mark and its template's mark come in one read (`variant_of.pp_opt_needs as template_needs`). The customer's name and the item codes travel in the request's body, never in the address.
- The check's `timeout_seconds` is 4 (it was 3). In a copy that a retailer already has, a changed service is switched off by the update until the retailer agrees again: keep yours as it is, and set `BUDGET` a second under it.
- Run as a container, the service finishes the call in hand when the platform stops it (the app template's `main()`).
- Manifest 0.3.0.

### 1.1.8

- The workflow opens already laid out in the Workflow Builder. The manifest carries the workflow's picture (`workflow_data`) and the box for each state and step (`workflow_builder_id`). Nothing else changed. Manifest 0.2.7.

### 1.1.7

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.1.6

- *Try it at the till* starts with marking the lens item group *Spectacles*: the first sale of a try went through, because no group had the mark. Words only; the service and the manifest are unchanged (manifest 0.2.5).

### 1.1.5

- Manifest 0.2.5.
- The prescription sheet and the lab job sheet print each power to two places, signed as an optometrist writes it (*-1.00*, *+2.00*, *0.00*), the prism to two places, the axis as a whole number (blank when there is no cylinder), and a contact lens's base curve and diameter to one place (*14.0*). Before, a field's format dropped a whole number's decimals (*-1*).

### 1.1.4

- Manifest 0.2.4.
- *Print* on a prescription opens the prescription sheet (the prescription's default print format): *Right eye* and *Left eye* rows with each value in its field's format, and a contact lens's base curve, diameter and brand only on a contact-lens prescription.
- Desk shows plain names (*Prescription*, *Lab order*, *Sent to lab*, *Lab orders to chase*) through the manifest's `translations` block.
- *The customer sets* says how to let an optometrist link the till sale on a lab order.

### 1.1.3

- Manifest 0.2.3.
- The lab job sheet says *Collect at* with the store's name (a read-only *Store name* field on the lab order), not the warehouse's record name with the company suffix. A lab order saved before the update prints the old name until it is saved again.
- The two eye rows read *Right eye* and *Left eye*: the shared language files translate a bare *Right* and *Left* as general words (a right, to leave), which a lab reads wrong.

### 1.1.2

- Manifest 0.2.2.
- The lab job sheet prints through the language files (`_()`) and takes its direction from the text (`dir="auto"`), so its words can be translated (Desk, Translation) and its direction follows the text, which reads right in a right-to-left language once translated; the lens values still print in their fields' format.
- The *Ready to collect* field's help text reads as a sentence, not a code condition. The condition to use in your Notification is in the [recipe](../../recipes/optical_prescriptions.md).
- *Your* where the text said *the shop's* (the description's Notifications and the Registered Application's settings).

### 1.1.1

- Manifest 0.2.1.
- The refusal at Pay names the item, not its code, and ends *try again* (it reads the same on an order, where there is no Pay): *Line 2: Single vision lens needs a spectacle prescription for this customer. Attach the customer or enter it in Desk, then try again.* The service reads the item's name once, at a refusal.
- *Print* on a lab order opens the job sheet (the lab order's default print format), so it is in the print picker.
- The settings field reads *Hours from UTC at your store*.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.0

- First version in the kit: eye tests and lab orders as the retailer's records, and lenses refused at Pay without a prescription of their kind in date.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
