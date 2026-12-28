# S26: Derived price lists

This app works out one price list from another and keeps the two in sync. For example, the selling list is 1.5 times the buying list, or the wholesale list is 0.9 of the retail list. A rule may name an item group, so dairy takes one mark-up and bakery another on the same list. When someone changes a price on the source list, the app changes the derived price within seconds. Nothing changes at the till: the cashier sells at the list's price as before. The app keeps and lists a price that a person set on the target list, and never overwrites it. When someone moves an item to another item group, the item takes its new group's price at the next pass. When someone deletes a source price, the app ends its derived price from yesterday. A rule's target list can be another rule's source list.

![A derived price rule in Desk, as the App library's copy shows it: from the supplier cost list to the retail list, for power tools, 1.5 times the cost, rounded up to the next 1](screenshots/01_a_rule_by_item_group.png)

**Industries:** every industry

## Start from it

```bash
ivn new acme_prices --from s26
```

## What to change

What a partner usually changes:

- the rule's numbers, on the `PP DPL Rule` record type in `manifest.json`: `factor`, `offset`, `rounding_step`, `rounding`, `floor`, `decimal_places`, and `item_group`;
- which rule prices an item, in `prices.py` (`pick`: the rule of the nearest item group, starting with the item's group and then each parent group; a rule with no group prices the rest);
- the formula and its rounding, in `prices.py` (source × factor + amount, rounded to the step, never below the minimum, `floor`);
- how the service follows the feed and writes prices, in `sync.py` (`settle`: one item on one list, the unit of all its work);
- which prices it reads, in `sync.py` (`GENERAL`: the prices for everyone, never one for a customer, a supplier or a lot).

More: the [recipe](../../recipes/derived_price_lists.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:** the rules (the source and target lists, the item group, the factor and the rest) and the decimal places to match its currency. One target list has one rule for each item group, and at most one with no group. The install and the manifest set the rights of the role **PP DPL Integration**; the retailer does not. The install gives it read on Item Price, the record type the feed follows, and `role_rights` give read on Price List, Item and Item Group and create and write on Item Price. With these rights the app's key can change any item price, so only the app's user has the role. **Needs POS build `2.1.0.691` or later:** on an earlier site, the install warns that `role_rights` is unknown and skips it. It then gives the feed's user no read right, so the events wait. The service's log names the record type that the site refused to let it read (`ivn logs`).

## Run it

```bash
ivn check
ivn try
```

The service runs on your server with the integration user's key in the environment: `sync.py run --base <site> --state state/dpl.sqlite --watch 5`, and `sync.py reconcile` reads every target price against its source and changes nothing.

**Hosted, for many retailers:** `service/app.py` with `app.json` is the same service as a function that runs a pass every minute. Each retailer's site connects automatically at install and hands over the key of the app's user (the app template's handshake). Each pass reads the rules and follows the feed first, so a price changed now never waits for a backfill. It then works out the items saved since the last pass (an item may have moved to another item group), and then any new rule, or any rule whose numbers or item groups changed, over its whole source list. It writes each rule's *What the service says*. `sync.py run` makes the same pass for one site. Set `IVN_LIBRARY_APP`, `DPL_PREFIX` (your prefix) and `PP_STATE`. A backfill reads a page of the source list, then the prices of that page's items at once, so a list of 30,000 items takes about 1,700 reads. One retailer's long work takes at most four minutes of a pass, and the next pass goes on where it stopped. The hosting may run several copies of the function, each with a working folder of its own, so the mark of each rule's last worked numbers is kept in the table of connected retailers (`IVN_SHOPS_TABLE`), where every copy reads it. The App library's *Derived price lists* is this sample, hosted.

## Try it at the till

- Try installs the rule list but does not run the service. On the tried site, make a separate user for yourself and give it your app's role ending *Integration* (your prefix, then Integration). Press *Generate Keys* on that user, not on the app's user, whose key belongs to the hosted part. Then run the service from `service/dpl/` in the app you made, as [Run it](#run-it) says. Set `DPL_KEY` and `DPL_SECRET` to that key, and `--base https://<the tried site>`.
- In Desk, search for *Derived price rule* (its name in the manifest's `translations`), make a rule from one price list to another and tick *Enabled*. Change an item's price on the source list: its derived price on the target list changes within seconds. Move an item to an item group with another rule: its price follows at the next pass.

At the bottom of each rule, *What the service says*:

![What the service says: Running, worked out over the whole list, and an item whose price was set by hand](screenshots/02_what_the_service_says.png)

## Versions

### 0.4.2

- **A retailer whose site is down holds up nobody else's prices.** The hosted service took its retailers one after another, and waited 20 seconds for a site that did not answer. It now serves 16 side by side.

### 0.4.1

- **A price made for one customer, one supplier or one lot never leaves the retailer's site.** The service read each changed price whole, a customer's with the name, and then left it alone (since 0.1.0). It kept none of them, and no price was wrong. Now the site itself leaves those prices out of every read (`GENERAL`), and the service asks for no field that names a customer or a supplier.
- **A factor typed wrong and put right a few minutes later leaves no price at the wrong figure.** On a list so long that a pass stopped at its share, the prices already written at the wrong figure stayed there until their cost next changed. With two copies of the function awake, a whole list could stay there (since 0.1.0). Now each rule gets a new mark when its numbers change, kept in the table of connected retailers before a price is written. When the numbers change back, that is another change: every copy works the whole list out again. An edit also stops the pass at its next page of 200 items, so fewer prices go wrong.
- **A price set by hand and then deleted hands its item back to the rule, whichever copy of the function takes the event** (an old limit of 0.4.0). A deleted price names no item. When the copy has no note of it, it reads the lists again.
- **A cost file of thousands is worked a page of events at a time**, not one price at a time: about 1.3 calls for each price, not 5.
- While the app works a changed list out again and one pass is not enough, the rule says *Running: working the list out again*.
- The hosted service's log says how many prices a pass wrote. It no longer names items.
- If you run the service yourself, the first pass works every list out again and writes only what differs.

### 0.4.0

- **An item moved to another item group takes its new group's price at the next pass**, not at its next cost change. The feed registration follows prices only, and an update may not add a record type to it. So the service reads the items saved since its last pass, one small read, with the right on Item that it already has. A group moved in the tree, or given a rule of its own, is worked out again too.
- **A price that no rule makes any more** (the item's new group has no rule, or the rule was switched off or given other lists) ends when the item has another price on that list for the same days. When it is the item's only price there, it stays, so the till is never left with no price, and the rule that made it names it. A price that a person set is never changed. When you delete a rule, nothing names the prices it leaves: switch it off first, and read what it says.
- **A rule that cannot run keeps its group.** A slip in one group's rule (a second rule for the same group, a floor finer than the decimal places) no longer hands the group's items to a wider rule at their next cost change. They keep their prices until the rule is put right. A rule that you switch off does hand them over, at the next pass.
- **One price that the site refuses never stops a pass.** The rule names the item, the pass goes on, and the app tries that price again the next day. The site refuses two prices of one item that start on the same day, so the service now writes over its own price of that day, and starts the day after a person's price that ended.
- **A person's price holds the days it sells on, no more and no less.** A price for next week leaves this week to the rule. A price typed over the app's own, or set beside it, holds a new cost too, until it is deleted. When it has an end date, the app writes the next price ahead, from the day after, so each site changes over at its own midnight. A price for a pack holds no single price.
- A cost for a pack (*Packing Unit*) gives no price while the item has a cost for the single unit.
- **What the service says** is written after every pass, not only after a whole list. It names a price set by hand on an ordinary day, and says *Switched off* for a rule that is off.
- The record type has a plain name in Desk: *Derived price rule*.
- **A cost file of thousands keeps no other retailer waiting** (the hosted form): one retailer gets at most four minutes of a pass, its feed included, and the next pass goes on. The events of one save read its row once. Rules that share their two lists read the source list once, so 30,000 prices under 40 rules take about 1,500 reads after a restart, not 18,000.
- When more than one copy of the service runs, a rule's names can lag until that copy restarts: each copy knows the events that it handled.
- A long list of names is cut by its length in the address, so item codes in any script fit a customer's site (4,094 bytes).
- If you run the service yourself, keep your state file: the first pass works every list out again and writes only what differs.

### 0.3.0

- The rule's *Decimal places* label says *your currency's* (the walk on a demo site).

- **A rule may name an item group** (`item_group`). The group's items, including those in its sub-groups, take that rule. For each item, the rule of the nearest group wins, and a rule with no group prices every other item. One target list has one rule for each item group. The app refuses both of two rules for the same list and group, as it refused two rules for one list before. When an item moves to another group, the new group's rule works out its price at the next change of its source price, on the same row, because the feed follows prices, not items. In the same way, the app takes over a row that a rule made before someone switched the rule off or deleted it. It never keeps such a row as a person's price. The app's role reads Item and Item Group (`role_rights`).
- A backfill now reads each page's target rows and stamps in one read each, not two reads for each row. The writes are the same, and a test runs both.
- **Each rule says what the service did** (`service_note`, *What the service says*, read only). It says why a rule does not run: two rules for one list and group, a loop, or two currencies. After the app works out a rule over its whole list, the note lists the prices that the app kept because a person set them manually. The app's role may write a rule only for this note.
- A stamp names its whole rule: *Retail* never counts *Retail Dairy*'s rows.
- **The hosted form:** `service/app.py` and `app.json`, a function that runs a pass every minute for many retailers.

### 0.2.3

- *Try it at the till* names the rule list as your app has it (your prefix, ending in *Rule*), never the sample's `PP` name, which a tried or published app does not have. Words only.

### 0.2.2

- *Try it at the till* names the role as your app has it (your prefix, then Integration), never the sample's name, and points at *Run it* for the command. Words only.

### 0.2.1

- *Try it at the till* says Try does not run this part, gives the one command that runs it against the tried site, and what you then see. Words only; no service or rule changes.

### 0.2.0

- The role's rights move into the manifest (`role_rights`), and the install gives the feed's user its read on Item Price, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 0.1.1

- First version in the kit: a price list worked out from another and kept in sync.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
