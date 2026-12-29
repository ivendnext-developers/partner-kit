# Expiry markdown: mark down stock as its expiry date nears

A grocery, bakery or pharmacy marks down stock whose expiry date is near, so it sells before it is thrown away. The retailer wants one rule (25% off from 5 days before expiry, 50% off from 2 days) applied the same way in every store. The cashier should not have to remember a percent. This recipe does it with the retailer's lot prices and one button. The retailer gives its perishable item groups their **markdown steps**. A manager ticks the lots in the **Batch** list and presses **Mark down**. Your service writes an **Item Price** for each lot, valid until the lot's expiry date, and the till rings the lot at that price. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants markdowns by expiry without code inside the retailer's iVendNext.

**Reference implementation:** `samples/s38_expiry_markdown/`.

**When to use it.** The retailer already tracks its perishables by lot, with expiry dates (Item: *Has Batch No*, *Has Expiry Date*). The till already prices a lot by its lot Item Price when the retailer has one, and already prints a lot's label with its price and expiry date. What is missing is the rule: which lots are inside a step today, at what price, and taking it off again. For a warning to the cashier when a shorter-dated lot is scanned, see S23 (*Checkout limits*); for a reminder before a lot expires, S27's batch-expiry reminder.

**The four rules, here.** No code runs inside the retailer's iVendNext. One address is called, your service, and only when someone presses the button. The service writes only the lot prices that carry its note. It never changes a price the retailer typed for a lot. It never overwrites an edit that someone saved after the service read the price. It never changes a price after the cashier has seen it: a lot's price is set before the sale, the way the retailer sets any price.

**Who needs a licence** for *Expiry markdown*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the manager and the cashier see

1. The manager filters the **Batch** list on *Expiry Date* (this week), ticks the lots and presses **Mark down**, then confirms: *"Lower the price of each lot you chose by its item group's first markdown, or its last one nearer expiry, until the lot expires?"*

   ![Three lots ticked in the Batch list on a demo site, and Mark down in the Actions menu](../samples/s38_expiry_markdown/screenshots/05_batch_list_mark_down.png)
2. Desk answers *Mark down: Marked down 2 lots. 2 lots not yet due.*, then gives each marked lot's name, item and price now: *MILK-L1 (Fresh milk 1 l): USD 2.99 until 26 Oct 2026.* (as many as fit; the rest are counted). The list reloads.

   Each marked lot now has a lot price on the retailer's selling price list. It is the item's price less the step's percent, rounded down to the currency's smallest unit. It is valid from today until the lot's expiry date, with the note *PP EXM: 25% off until it expires* (the library's copy writes *IVENDNEXT EXM: …*).

   Every other selling price list in that currency that prices the item (a member, regional, trade or payer list) gets a lot price too: the same step's percent off that list's price. The till prices a customer's sale from the customer's list only. Without these prices, a member would pay their full member price for a marked-down lot.

   ![The answer on a demo site: Marked down 2 lots. 1 lot not yet due.](../samples/s38_expiry_markdown/screenshots/07_marked_down.png)

   ![A lot price on a demo site: 3.00 instead of 4.00, until its expiry date](../samples/s38_expiry_markdown/screenshots/08_lot_price.png)
3. The manager prints the lot labels at the till (*Print label*, the lot chosen): the label shows the lot's price and its expiry date.
4. The cashier scans as always. A scanned lot label rings its lot at the markdown.

Pressed again, the button writes nothing: *2 lots already marked down.* Pressed the next morning on the same lots, a lot that reached the last step is changed to it, and a lot past its date has the markdown taken off.

## Steps

1. **Add the steps to Item Group** (two steps; a group without steps takes the nearest group above it that has some):

   ```json
   "custom_fields": [
     {"dt": "Item Group", "fieldname": "pp_exm_days_1", "fieldtype": "Int", "label": "First markdown: days before expiry", "insert_after": "parent_item_group"},
     {"dt": "Item Group", "fieldname": "pp_exm_pct_1", "fieldtype": "Percent", "label": "First markdown (% off)", "insert_after": "pp_exm_days_1"},
     {"dt": "Item Group", "fieldname": "pp_exm_days_2", "fieldtype": "Int", "label": "Last markdown: days before expiry", "insert_after": "pp_exm_pct_1"},
     {"dt": "Item Group", "fieldname": "pp_exm_pct_2", "fieldtype": "Percent", "label": "Last markdown (% off)", "insert_after": "pp_exm_days_2"}]
   ```

   iVendNext keeps a blank number as 0, so your service cannot tell a blank *days* from a typed 0. Say in the field's help what 0 does, and do that: here a first markdown with 0 days is no step, and the last one starts on the expiry date itself.

2. **Add a settings record type** whose record *Default* names the selling price list the tills sell from, and the retailer's hours from UTC (the retailer's local day decides how many days a lot has left). See the sample's `manifest.json`.

3. **Add the button on Batch**, on the form and the list, and the service that answers it ([Desk action recipe](desk_action.md)). Give the button to *Item Manager* (the engine's one role that reads Batch) and to a role of your app that `role_rights` gives read on Batch, for the stock officers who do the near-expiry check. At every press, iVendNext checks again that the user may read each ticked lot. The button sends each lot's name, item and expiry date:

   ```json
   "extension_subscriptions": [
     {"key": "markdown", "point": "desk_action", "label": "Mark down service",
      "endpoint_url": "https://your-service.example/press/markdown", "timeout_seconds": 10}],
   "desk_actions": [
     {"record_type": "Batch", "label": "Mark down", "placement": "both", "service": "markdown", "roles": ["Item Manager", "<PREFIX> Markdown"],
      "on_draft": 1, "on_submitted": 0, "send_fields": "name, item, expiry_date",
      "confirm_text": "Lower the price of each lot you chose by its item group's first markdown, or its last one nearer expiry, until the lot expires?"}]
   ```

4. **Add a feed registration** for the app's user, and name no user. From POS version 2.1.0.667 the install makes a separate user for the app and names it. For a hosted service that serves many retailers, the retailer's site hands over that user's key after the install or an update. (Use *Connect again* only if the site could not reach the app, or a key was lost or changed.)

5. **Write the service** (`samples/s38_expiry_markdown/markdown.py` and `service/app.py`, standard library). For each press:
   - check the signature (the subscription's secret);
   - read these with the app's user, as list reads (`GET /api/resource/<type>?fields=…&filters=…&limit_page_length=0`):
     - the settings record *Default*;
     - its price list (a selling list that is switched on) and the list's currency (its smallest unit);
     - the ticked lots (`item`, `expiry_date`, `batch_qty`, `disabled`) and their items' groups;
     - the item group tree with the steps (`lft`, `rgt`);
     - the other selling price lists that are switched on in the same currency, and those items' prices on all of them. Ask for general rows alone: *Customer* and *Supplier* not set, at the read (`GENERAL` in `markdown.py`). A row that your service drops has already left the retailer's site. Do not filter on the lot: you need those rows too;
     - cut a long list of names into several reads: a site refuses an address over 4,094 bytes (`chunks` in `markdown.py`);
   - for each lot: the days left (the retailer's day); the steps of its group or the nearest group above with any; the step reached (the one with the fewest days the lot has reached); the item's price valid today for any customer, **one for each unit**. Where the item has a price each and one by the pack (*Packing Unit*), take the price each alone; with no price each, take the smallest pack's. Never leave a lot two prices for one unit that start on one day: when a cashier scans the item's barcode, iVendNext takes either one and does not check its packing unit;
   - a lot with a price the retailer typed for everyone (no note of yours): leave it and say so. A price for the lot made for one customer is not one: your service never reads it, it stays as it is, and the lot is marked down for everyone else;
   - a lot past its date, with no stock, outside every step, or whose item has no price: delete your row for it, if any;
   - otherwise write the lot's row (`POST /api/resource/Item Price` with `batch_no`, `price_list_rate`, `valid_from` today, `valid_upto` the expiry date and your `note`), or change your row when the step moved (`PUT` with the row's `modified` as read). Write nothing when it is already right. Do the same on each other selling list in that currency that prices the item, from that list's price, and take your row off a list that no longer prices it. On a list that has only a price by the pack, use the main list's price for one unit, less the percent: that is what one unit rings at there;
   - stop writing after 5 seconds (iVendNext waits 10) and say how many lots are left; a lot has one write a selling list that prices it, so at a chain with a list a store one lot may need more than one press. Then delete up to 20 of your rows whose date has passed, anywhere (ask for general rows here too). Answer `{"refresh": true, "message": …}` with a count for each outcome and each marked lot's price now, in the item's stock unit, until its expiry date (whole lines only, within the 280 characters; the rest counted). The person who pressed then sees what the lot rings at.

6. **Check it** before it reaches a retailer: `python3 tools/check/check.py samples/s38_expiry_markdown` (iVendNext's checker and its install's two extra refusals).

## What the retailer does

1. **Install the app.** The install adds the four step fields, the settings record type, the app's role and a separate user for the app, `pp_exm@integration.example` (`pp_exm@integration.invalid` where an install before release 27.1.0 made it), which has that role alone and works through the API only (from POS version 2.1.0.667; no one makes a user or a key).
2. **The role's rights are in the manifest.** The manifest's `role_rights` give the app's role these rights, so the retailer's administrator gives none (POS version `2.1.0.691` or later; on an earlier site the install skips them and the service's log names the record type it was refused):

   | Record type | Right | Why |
   |---|---|---|
   | Batch | Read | the ticked lots |
   | Item | Read | each lot's item group (with *select* alone iVendNext answers only the fields it lists for search, which a retailer may change) |
   | Item Group | Read | the steps, and the tree they are read up (with *select* alone iVendNext lists the names only, and every lot reads as having no steps) |
   | Price List | Read | the settings' list, its currency and the other selling lists in it |
   | Currency | Read | the currency's smallest unit |
   | Item Price | Read, Write, Create, Delete | the item's price, and each lot price |

   The role reaches every price on every list: it belongs to the app's user alone.

   One more row gives the people's role, `<PREFIX> Markdown`, read on Batch, so a stock officer the retailer gives it to opens the lots and presses *Mark down* (the engine lets Item Manager alone read Batch). It writes no price itself: the app's user does.
3. **The feed** *PP EXM Markdown feed* is on from the install. The site connects a hosted service itself after the install or an update, and hands it the user's key (**Connect again** on the app only if the site could not reach the app, or a key was lost or changed). A service for one retailer takes the key the retailer makes on that user (User, **Generate Keys**).
4. **Fill in the settings** (*Default*: the price list, the hours from UTC) and **give the steps** to the perishable item groups.

   ![The steps on an item group on a demo site: 25% off from 5 days before expiry, 50% off from 2 days](../samples/s38_expiry_markdown/screenshots/03_item_group_steps.png)
5. **Read what a press sends** in **Retail Extension Subscription**: the service and the button are on from the install, under the one consent.

## Limits

- **A press, once a day.** There is no run without a press: the manager who prints the lot labels presses it.
- **Lot-tracked items only.** An item with no lots has no expiry date.
- **The till offline.** While any lot on the site has a lot price (expired ones included), the retailer's tills do not sell a lot-tracked item offline. The till's offline price list has no lot in it, so the till refuses the line rather than promise one price and book another. The next press removes expired prices, up to 20 a press; the tills sell lots offline again from their next start once none is left.
- **The item's tile** shows the item's own price, never a lot's; the line and the receipt carry the lot's.
- **A line from several lots** is priced once; scan each lot's label. **A customer with a price of their own**, for the item or for the lot, pays it on a scanned lot, not the markdown. On an item's barcode iVendNext picks the lot and every customer pays the lot's markdown: scan the lot's label for such a customer. A price list kept for one customer or payer is a selling list like the others: your service reads its prices and marks lots down on it.
- **A price by the pack** (*Packing Unit*) does not apply to a marked-down lot: six ring at six times the lot's price, even where the item's price by the six is lower. An item with a price by the pack and no price each on any list keeps it on the lot.
- **A price you edit on the app's row** (its note starts with the app's prefix) is the app's again at the next press: write a different note to keep it.
- **Which lot rings.** A scanned lot label names its lot. An item's barcode lets iVendNext pick the lot (Stock Settings *Pick Serial / Batch Based On*): with *Expiry*, the lot nearest its date sells first.
- **Regulated prices.** Put steps only on item groups whose every item may be sold below its price: a group below takes its parent's steps, and a percent of 0 is no step, so a group of price-regulated medicines must not sit under one with steps.
- **The first press.** After the first press, restart the tills (or sign them in again) before they go offline: a till started before any lot had a lot price keeps selling lots offline at the item's price, above the markdown on the label. After the first press on version 1.1.2 of the sample (which marks down the other selling lists too), restart each store's tills again, so their offline price check knows the new lot prices.
- **No answer in time.** If the service does not answer in time, some lots may already be marked down: press again, and a repeat writes nothing.
- **One set of steps per item group,** one price list per site in the settings; every other selling list in its currency that prices the item is marked down from that list's price; up to 100 lots a press.
- **A price changed.** A lot already marked down keeps the price made from the item's old price until the next press: press Mark down again on lots already marked down. When a new price starts on a later day, press on that day or after.
- **Removing the app** leaves the lot prices it wrote. Delete them first (Item Price filtered on *Note*); nothing removes them after, and while they exist the tills do not sell lot-tracked items offline.

## Technical notes

### What the service sends and writes

- **Each press sends** the ticked lots' names, items and expiry dates, the pressing user (an e-mail address) and the language. The consent the System Manager reads lists exactly these.
- **The service reads** the settings, the price list and its currency, the other selling lists in that currency, the lots, their items' groups, the item group tree and those items' general prices on those lists, **and writes** each lot's Item Price. It never asks for a price made for one customer or one supplier. It keeps nothing of a press. A hosted copy keeps each retailer's press secret and the app user's API key, which the retailer's site hands over, until the retailer removes the app.
- **The rounding** is down, to the currency's digits from its number format (`#,###.##` → 2, `#,###.###` → 3, `#,###` → 0; the yen counts 100 sen and shows none), so the customer never pays more than the step promises at that grain. The rounding is to the currency's digits (its number format); a site whose currency precision is set to fewer digits rounds the line again, which can add up to half of its smallest unit.
- **The service never overwrites** an edit saved meanwhile: an update carries the row's `modified` as read, and iVendNext refuses a stale one (`TimestampMismatchError`); the answer asks for another press. Two presses that create the same lot's row at once: iVendNext refuses the second as a duplicate, and its answer asks for another press, which finds the row right.
- **No error text from iVendNext** reaches the user. The service branches on the error's type (`exc_type`) and never shows its message.
