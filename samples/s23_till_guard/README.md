# S23: Checkout limits

This sample puts the common checks that a retailer wants before the till takes money into one app. It has a check before payment and a capture on scan. Its rules are:

- no line at a placeholder price;
- a maximum quantity of one item on a line;
- a maximum number of lines on one sale;
- the most of each listed item that one customer may buy in so many days, at all the retailer's tills;
- no line below its lowest price;
- a yes or a manager's approval for a large sale;
- a question at Pay for a walk-in sale;
- a question or a shelf-life warning when the cashier scans a flagged item.

Each rule is off until the retailer sets it in the app's settings record in Desk; a limit per customer is a record of its own, one for each offer. At the till, the cashier sees a refusal in the app's words, a question, or a manager's sign-in.

![The settings record with Warn of a shorter-dated batch instead of asking ticked](screenshots/till-guard-rules-settings.png)

![A limit per customer filled in for a weekend offer: two items, one per customer, From and To set](screenshots/till-guard-rules-limit.png)

![The till refusing a sale: 1 per customer on this offer, and this customer has bought 1. Take 1 off.](screenshots/till-guard-rules-limit-refused.png)

**What is in it:** a check at Pay, a capture on scan.

**Industries:** Electronics and phones

## Start from it

```bash
ivn new acme_guard --from s23
```

## What to change

What a partner usually changes:

- **The rules:** `on_check` and `on_scan` in `guard.py`, and the retailer's settings, which `settings_of` reads.
- **The settings:** the fields of `PP TGR Settings` in `manifest.json` (`max_qty_per_line`, `max_lines_per_sale`, `lowest_unit_price`, `lowest_price_list`, `approval_from`, `approval_answer`, `walk_in_question`, `walk_in_yes`, `walk_in_no`, `confirm_question`, `warn_shorter_shelf_life`).
- **A limit per customer:** the fields of `PP TGR Customer Limit` in `manifest.json`, `over_limit` in `guard.py` for the rule and its words, and `held` for what counts as bought. If your app limits something else for each customer, copy `held`: it knows orders, hand-overs, changes and returns.
- **Which items are asked about at the scan:** the field `pp_tgr_confirm_at_scan` on Item in `manifest.json`.
- **The words the cashier reads:** the messages in `guard.py`.
- **What it reads of the retailer's records:** one field at a time, by name (`read_field` in `service/app.py`). Never open a POS Profile or a batch by its name: the whole record holds the sign-in name of everyone assigned to the till, or the batch's supplier.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.
- **The services' names:** `label` on the two services in `manifest.json`. Choose them before your first install, and then leave the check's entry as it is, its label too. On release 26.12.0, an update that changes the entry takes *May ask for a manager's approval* off the check, and says nothing of it. A sale that needs a manager then goes on, flagged, until the retailer ticks it again. From release 27.1.0 an update keeps the tick.

More: the [recipe](../../recipes/till_guard.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the managers who set it up.

**The customer sets:**

- the rules they want, in the `Default` record of *Checkout limits settings* (`PP TGR Settings`); 0 or blank is off. Among them is the question to ask at Pay when the sale is the walk-in's, for example *Walk-in sale. Pay without a club number? To add one, go back and search their phone or name in Scan or search.* Once every till runs POS build 2.1.0.749 or later (every release from 26.12.0 has it), the question can have its two buttons, *Pay as walk-in* and *Add club number*;
- the items to confirm at the scan;
- a price list of lowest prices. A store's *Time Zone* on its Warehouse says when a dated price starts and ends: blank there, the site's own day is used;
- for an offer or a scarce product, a *Limit per customer* (`PP TGR Customer Limit`): its items, the most, and the offer's own dates, or in how many days;
- for a manager's approval, who may approve.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, set Most of one item on a line to 50 in the app's settings.
- Sell 51 of one item; the till stops it at Pay.
- Close the till day when you are done.

## Versions

### 1.9.0

- **An exchange is judged on the difference the customer pays.** The till sends the new goods of an exchange made from its receipt as a sale of their own, so a swap that cost 20.00 called a manager when the new item reached the approval amount. From release 27.1.0 the till names the exchange (`exchange_of`); `to_pay` in `guard.py` takes off what the goods coming back were sold at. The question says *On this exchange the customer pays 500.00 AED or more.*
- **A walk-in's exchange is not asked the walk-in question,** from release 27.1.0. An exchange keeps the customer of its first sale, so *No* led nowhere.
- **On release 26.12.0 nothing in the call tells an exchange from a sale,** and the service does not guess: both are answered as before. The two settings' help says so.
- **Most lines on one sale counts the lines the cashier sees** (`lines_rung`). A promotion on two of five units books the line as two rows, and a pricing rule's free item is a row too: a sale of 20 lines was refused at a limit of 20 with *This sale has 21 lines.*
- **The scan's question names the item.** The till sends a scanned item's code alone, and the cashier read *100234: Check this item …*. The service now reads the item's name, that field alone, beside the settings, and keeps it for a day. When it cannot be read in time, the question names the code. A long name is cut so that the retailer's own question is whole.
- Where tax is added on top of the prices, the goods coming back carry the new sale's own rate, because the check is sent no tax for each line. With one rate and no delivery charge it is exact; a charge is in the till's tax too, and moves the difference a little.
- Manifest 0.9.1: the help under four settings. No new right. In a copy, take `guard.py`, `service/app.py`, `tests/` and `manifest.json` again.

### 1.8.2

- **With no settings saved yet, a limit per customer works, and a ticked item asks the standard question.** Every rule in the settings is off. The site names the missing record by the record type's plain name (*Checkout limits settings Default not found*), and the service looked for the code name. So until someone saved the settings, it took the site for unreadable: every sale was answered as *When the service is down* says (as listed, it went on and was flagged for review), no limit was held and no question was asked.
- The service alone: in a copy whose settings record type has a plain name, take `service/app.py` again.

### 1.8.1

- **The warning of a shorter-dated batch shows from far away.** Its reads each opened a new connection, so with a site on another continent (0.45 seconds a read) it never came in its one second. One call now keeps its connection open (`keepopen.py`, in the app template): 0.9 seconds in the same test, with three batches. A limit per customer and the lowest prices read faster too.
- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no sale was judged. The test now reads the settings and the limits, and what each rule that the retailer has switched on asks for, of records that nobody has, with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a sale is answered has not changed, but that a read whose connection closed is asked once more.
- One right does not show in the test: a *Read* on Item taken away. The site still lets every app list its items' names.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.8.0

- **A limit per customer.** A new record, *Limit per customer* (`PP TGR Customer Limit`), holds an offer's items, the most of each that one customer may buy, and the offer's own dates, or in how many days. At Checkout the service adds what this customer already bought of them at any till, less what came back, and refuses what goes over, saying what to take off: *Air Fryer 4 L: 1 per customer in 3 days, and this customer has bought 1. Take 1 off.* A walk-in is held to it on each sale alone, since every walk-in is one record. The refusal comes after the other refusals and before the approvals, and nobody can approve past it. A customer who is over already may still exchange like for like and change an order.
  - **What counts** (`held` in `guard.py`): till sales; an order on the day it was first placed, however often it is changed; what was handed over before a change; free units; a case as what it holds. A return comes off when its sale counts, and so does a piece brought back with no receipt. A quotation, a sale on hold and an invoice made in Desk do not count.
  - **The days are the site's own.** An app has no right to the site's time zone, so the service asks for one till sale of *today*, which iVendNext works out on its own clock (`read_day` in `service/app.py`).
  - **From release 27.1.0** the till names the sale an exchange gives back (`exchange_of`) and the order a change replaces (`changes_order`), and both are judged. On release 26.12.0 an exchange of a limited item is refused (a return first, then a new sale), and a change to an order is not judged.
- **The app's user reads two more record types,** POS Invoice and Item (`role_rights`), so an update asks for the retailer's consent. The service asks for the listed items' lines alone: no payment, no price, no other item. The customer's name goes in the request's body, never in its address.
- **One hosted service answers the sites that have updated and those that have not.** A site without the new record type refuses it as it refuses a record type the app has no right to, so the service asks for a hidden field of the settings beside it (`read_updated`): a site without that field has no limits, and no sale of its is flagged.
- **A lowest price in a store with no *Time Zone*** starts and ends on the site's own day. Up to 1.7.0 it went by UTC, and it still does on a site that has not updated.
- The check has 2.2 seconds of its own (2.0 before), and its reads run side by side. Manifest 0.9.0.

### 1.7.0

- **The people assigned to a till, a store's phone and a batch's supplier are no longer read.** Up to 1.6.0 the service opened three records whole. With the walk-in question on, it opened the store and the till's POS Profile, about once a minute for each till that sells: the store's phone and address, and the sign-in name of everyone assigned to the till. With the shelf-life warning on, it opened each batch, its supplier included. It kept none of that. It now asks for one field of each, by name (`read_field` in `service/app.py`): the store's cash customer, the POS Profile's customer, the batch's expiry date. No rule, question or warning changes by that. The till's own call still names the cashier and the sale's customer, as the check's and the capture's contracts say; S23 uses the customer alone. In a copy of S23, take `service/app.py` again.
- **A lowest price starts and ends on the store's own day.** Up to 1.6.0 its dates were read in UTC: with 9.00 until the 23rd and 8.00 from the 24th, a New York till took 8.00 as the lowest price from 19:00 on the 23rd, and a Singapore till kept 9.00 until 08:00 on the 24th. The store's time zone is the *Time Zone* on its Warehouse, read by name, and only when a price starts or ends about today; with none set, the dates are read in UTC as before (`dated` in `service/app.py`). The till itself prices by the site's date, so a store in another time zone than its site can be asked between the two midnights.
- **A lowest price by the pack counts for whole packs only.** Up to 1.6.0 the newest price won whatever its *Packing Unit*: with 9.00 each and a newer 7.00 by the ten, one unit passed at 7.50. A price that the line's quantity does not fit is now passed over (`lowest_of` in `guard.py`), and of two prices from the same day, the one by the larger pack counts first. An item priced by the ten alone now needs an approval for a single one: give it a price for one too.
- The app has a new name: it was *Till guard rules*. Its id, its address and its record types stay. Desk says *Checkout limits settings*. The two services keep their earlier names, *Till guard rules* and *Till guard* (*What to change* says why). The manifest's `role_rights` give every read, so two settings no longer ask the administrator to give one. Manifest 0.8.0.

### 1.6.0

- The walk-in question can now name its two buttons (POS build 2.1.0.749 and later). Two new settings are next to the question: *Yes button for the walk-in question* and *No button for the walk-in question*, each up to 30 characters, for example *Pay as walk-in* and *Add club number*. With both set, the till shows them in place of *Yes* and *No*. So the question does not need to spell out its answers, and it can tell the cashier where to add the member (*Walk-in sale. Pay without a club number? To add one, go back and search their phone or name in Scan or search.*). The first button goes on to payment, and the second goes back to the sale, as before. With either one blank, the till shows *Yes* / *No*. Leave both blank while any till runs an older build. An older till refuses an answer with buttons, so it skips the question and flags the sale. Every iVendNext release from 26.12.0 carries that build, and a till runs it once it reloads: by itself when it opens with no sale on screen, or when the cashier presses **Reload** on *A new version is ready*. To read the site's build in Desk, open the menu at the top of the sidebar, then **Help**, then **About**: *Installed Apps* reads *iVendNext POS app: V3.0.0.791* on release 26.12.0. A 3.0.0 build number does not compare with a 2.1.0 one (V3.0.0.791 has 2.1.0.749 but not 2.1.0.785): go by the release, which your release notes name. Manifest 0.7.0.

### 1.5.0

- A new setting, *Question to ask at Pay for a walk-in sale*: a question that the retailer writes; blank is off. At Pay, the till asks the cashier this question when the sale's customer is the store's walk-in customer (the warehouse's cash customer or the till's default customer). Word it so that each button is plain, for example *Walk-in sale. Yes: pay as walk-in. No: go back and add the member.* Yes goes on, and No goes back to the sale. The till does not ask it for a named customer, a return or an exchange. A walk-in sale that needs a manager (a large sale, or a line below its lowest price) gets the manager's question instead of this one. Each press of Checkout takes one answer, and the manager's rule still applies. If the app cannot read the walk-in customer, the sale goes on: the question is a reminder and never stops the sale. The app's user gains read on Warehouse and POS Profile (`role_rights`). Manifest 0.6.0.

### 1.4.3

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.4.2

- A refusal now names the item as the cashier knows it (*6 of USB-C Cable (1 m)*). Before, it gave the item code. The check's lines carry the name from POS build `2.1.0.697`, and the refusal uses the code when a line has no name. The refusal for too many of one item on a line says how many to take off. The manifest is unchanged.

### 1.4.1

- Desk shows plain names (then *Till guard settings*) through the manifest's `translations` block, so a search for the app's name finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.5.1.

### 1.4.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.3.0

- Two new rules: the most lines on one sale, and a lowest price per item and unit.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.2.0

- Adds the shelf-life warning. We ran it on the bench and walked it on a demo site.
- If the app fails to read the shelf life, it allows the scan and never refuses it.

### 1.1.0

- First version in the kit: several till rules in one app, a check before payment and a capture on scan.
- We host it as a function, paid per call. The app checks what an exchange sells.
